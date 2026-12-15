# Engineering conventions

Follow the conventions in the touched area rather than reformatting unrelated files. The enforced checks are the TypeScript build/typecheck and the relevant frontend or pytest regression suites. This guide does not introduce a formatter, typechecker or test dependency.

## Frontend (`apps/web`)

- Keep routing in `router`, HTTP requests and query keys in `api`, feature state and actions near their views, and shared UI in `components`. `App` wires these owners together; it should not gain a second copy of feature state.
- Use PascalCase for components, `use…` for hooks, camelCase for local values, and explicit `import type` for type-only imports. Type new API and component boundaries instead of introducing `any`. Keep API wire field names unchanged; normalize them at the boundary, not in multiple renderers.
- Keep server state in the existing query boundary and unsaved edits in local draft state. Do not introduce a second write path or replace an explicit recovery action with an automatic retry. Check state survival across navigation and mobile/desktop transitions when touching the composer or editor.

## Backend (`apps/api`)

- Use snake_case for Python modules/functions, PascalCase for models, and annotations at service and data boundaries. Route handlers should translate HTTP and validate requests; services own orchestration and persistence, and the engine owns prompt/transport logic.
- Import symbols from their defining module in new code. Existing service re-exports may have external module callers: check usages, including test patch seams, before removing any flagged import.
- Separate a behavior-changing refactor from style-only cleanup. Retain the current owner and state transitions for durable jobs, approvals, retries, cancellation and database transactions.

## Tests

- Test outcomes at the smallest boundary that can observe them. Prefer direct calls for deterministic transforms, API/job tests for persisted behavior, and actual browser interactions for focus, routing, accessibility and layout.
- Remove duplicate fixtures/matrices only after naming the surviving assertion. Keep privacy/security policy, durable job/receipt behavior, and backward compatibility tests even when they look similar to happy-path coverage.
- Avoid tests that assert private identifiers, exact markup or folder layout unless the detail is itself an application contract. Do not replace real UI imports with copies merely to avoid a fixture error.
- Run changed test files and `npm run typecheck` / `npm run build` for frontend changes. See [frontend behavior checks](../apps/web/tests/README.md). Browser probes must block or mock live API requests; backend tests use an isolated database and fake transports.
