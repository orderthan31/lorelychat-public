import assert from 'node:assert/strict';
import { chromium, expect } from '@playwright/test';
import { createServer } from 'vite';
import { testViteCacheDir } from './isolated-vite-cache.mjs';

const server = await createServer({
  cacheDir: testViteCacheDir,
  envFile: false,
  server: {
    host: '127.0.0.1', port: 0, hmr: false, watch: null,
    proxy: { '/api': 'http://127.0.0.1:1', '/uploads': 'http://127.0.0.1:1' },
  },
  logLevel: 'error',
});
let browser;
try {
  await server.listen();
  const origin = `http://127.0.0.1:${server.httpServer.address().port}`;
  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 850 }, reducedMotion: 'reduce' });
  const errors = [];
  const writes = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.addInitScript(() => localStorage.setItem('lorechat-language', 'ko'));
  await page.route('**/*', async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin) return route.abort();
    if (!['GET', 'HEAD'].includes(request.method())) {
      writes.push(url.pathname);
      return route.abort();
    }
    if (url.pathname.startsWith('/api/')) return route.fulfill({ json: [] });
    return route.continue();
  });
  await page.goto(origin);
  const header = page.getByRole('banner');
  for (const label of ['커맨드', '프리셋']) await expect(header.getByRole('link', { name: label, exact: true })).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  const openMenu = () => page.getByRole('button', { name: '메뉴 열기', exact: true }).click();
  const navigation = page.getByRole('navigation', { name: '주요 메뉴', exact: true });
  await openMenu();
  await expect(navigation.getByRole('link', { name: '커맨드', exact: true })).toBeVisible();
  await expect(navigation.getByRole('link', { name: '프리셋', exact: true })).toBeVisible();
  await navigation.getByRole('link', { name: '대화방', exact: true }).click();
  await expect(page).toHaveURL(`${origin}/conversations`);
  await expect(navigation).toBeHidden();
  await openMenu();
  for (const label of ['커맨드', '프리셋']) await expect(navigation.getByRole('link', { name: label, exact: true })).toHaveCount(0);
  await expect(navigation.getByRole('link', { name: '홈', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: /모드로 전환/ })).toBeVisible();
  assert.deepEqual(errors, []);
  assert.deepEqual(writes, []);
  console.log('PASS actual home shortcuts, home-only drawer navigation and persistent footer');
} finally {
  await browser?.close();
  await server.close();
}
