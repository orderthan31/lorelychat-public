import asyncio
import json

import pytest

from app.db.models import Message
from app.engine.llm_client import LLMClient, LLMResponse
from app.services import conversation_service
from app.services.generation_execution import run_message_generation_job_in_session


@pytest.mark.parametrize('size,silent_count,outcome', [
    (4, 0, 'complete'), (8, 4, 'complete'), (5, 0, 'complete'),
    (20, 1, 'complete'), (20, 1, 'invalid'), (5, 0, 'cancel'),
])
def test_room_turn_only_plans_when_many_characters_can_speak(client, session, monkeypatch, size, silent_count, outcome):
    cast = []
    for n in range(size):
        response = client.post('/characters', json={
            'name': f'인물{n:02d}', 'description': '열쇠로 문을 열어줬다.' if n == size - 1 else '일행',
            'persona': '본문용 전용 설정 ' + '장문설정' * 96 + f'CARD-{n:02d}',
            'speech_style': f'VOICE-{n:02d}',
        })
        assert response.status_code == 200
        cast.append(response.json()['id'])
    room = client.post('/conversations', json={
        'mode': 'character_character', 'title': '군상극',
        'participants': [{'type': 'user', 'id': 'user_001', 'order_index': 0}] + [
            {'type': 'character', 'id': cid, 'order_index': n + 1,
             'role': 'silent' if n < silent_count else None} for n, cid in enumerate(cast)
        ],
    }).json()['id']
    session.add(Message(id='cast-history-a', conversation_id=room, speaker_type='character',
                        speaker_id=cast[0], content='다들 봤지?', thought='UNSHARED_INNER_THOUGHT'))
    session.add(Message(id='cast-history-b', conversation_id=room, speaker_type='character',
                        speaker_id=cast[1], content='응, 열쇠가 없었으면 큰일이었어.'))
    session.commit()
    calls = []
    original_chat = LLMClient.chat

    async def chat(self, messages, **kwargs):
        calls.append((self.purpose, messages, self.transport_retry_attempts()))
        if self.purpose == 'chat_speaker_selection':
            if outcome == 'cancel':
                assert not session.in_transaction()
                cancelled = client.post(f'/conversations/{room}/generation-jobs/{job_id}/cancel')
                assert cancelled.status_code == 200
            primary = cast[0] if outcome == 'invalid' else cast[-1]
            return LLMResponse(content=json.dumps({'primary_id': primary, 'supporting_ids': [], 'reference_ids': [cast[1]]}), provider='mock', model='mock', finish_reason='STOP')
        return await original_chat(self, messages, **kwargs)

    monkeypatch.setattr(LLMClient, 'chat', chat)
    queued = client.post(f'/conversations/{room}/messages/jobs', json=dict(
        speaker_type='user', speaker_id='user_001', content='아까 열어준 사람은 그 열쇠 어디서 난 거야?',
    ))
    assert queued.status_code == 200
    receipt = queued.json()
    job_id = receipt['job']['id']
    session.rollback()
    asyncio.run(run_message_generation_job_in_session(session, job_id))
    job = client.get(f'/conversations/{room}/generation-jobs/{job_id}').json()
    purposes = [p for p, _, _ in calls]
    rows = conversation_service.list_messages(session, room)
    assert any(row.id == receipt['incoming_message']['id'] for row in rows)
    if size - silent_count <= 4:
        assert purposes == ['chat_generation']
        assert job['status'] == 'completed'
        return
    assert purposes == (['chat_speaker_selection', 'chat_generation'] if outcome == 'complete' else ['chat_speaker_selection'])
    _, planning, retries = calls[0]
    wire = str(planning)
    assert retries == 1
    assert all(cid in wire for cid in cast)
    assert 'UNSHARED_INNER_THOUGHT' not in wire
    assert 'VOICE-' not in wire and 'CARD-' not in wire
    planner_input = json.loads(planning[-1]['content'])
    assert len(planner_input['roster']) == size
    assert all(len(row['persona_hint']) <= 100 for row in planner_input['roster'])
    if outcome != 'complete':
        assert job['status'] == ('cancelled' if outcome == 'cancel' else 'failed')
        assert not job['generated_message_ids']
        if outcome == 'invalid':
            original = next(row for row in rows if row.id == receipt['incoming_message']['id'])
            assert original.metadata_['generation_error_code'] == 'speaker_selection_failed'
        return
    assert job['status'] == 'completed'
    draft = str(calls[1][1])
    assert f'VOICE-{size - 1:02d}' in draft and 'VOICE-01' not in draft
    assert '인물01' in draft
    assert {row.speaker_id for row in rows if row.id in job['generated_message_ids']} == {cast[-1]}
