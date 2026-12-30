# M07 maintenance review

This review covers the Mini App, FastAPI services, Telegram launch path, analysis worker, test harnesses and build configuration. The project remains in simulation mode. The changes require no SQL migration and preserve the generated API schemas.

## Findings and fixes

| Area | Failure or maintenance risk | Change and regression coverage |
| --- | --- | --- |
| Workspace access | A retained WebView could restore the previous account's screen. Direct links could expose navigation for the other role. | The server checks the launch digest on session restoration. React mounts only the verified workspace. The HTTPS suite switches accounts in both directions and tests links across roles. |
| Session expiration | Invalid JSON in a 401 response could prevent the private UI from clearing. Logout repeated the CSRF logic for other writes. | Fetch and upload transports honor the HTTP status even on unreadable bodies. Logout uses the shared write dependency. Duplicate CSRF headers are rejected. See the client, upload and auth API tests. |
| Design drafts | Reopening a cached draft skipped the fetch that populated a second copy of the current design. Saves could silently stop. An unrelated error could offer draft initialization to the owner. | The editor reads the query result. Updates synchronize both design and request links. Initialization is available only on the specific customer draft error. The design page tests exercise both cases. |
| Printing intake | Batch validation could leave partial draft items. A cancelled upload could start the next file. Navigating away during item creation could start an upload on a closed page. | Validate size and count before creating items, stop the batch on failure and keep exact retry keys. The printing page tests cover cancellation, navigation and retries. |
| Simulation pricing | Refreshing the version at publication could overwrite a concurrent edit. A pasted policy could target a different stage. Nonfinite rounding steps were handled inconsistently. | Publish against the reviewed version and reject a stage mismatch. Reject nonfinite steps before Decimal comparisons. See the pricing panel and pricing engine tests. |
| Analysis | A timestamp in the query key retained a separate result set for every poll. Excessively nested worker output could stop the processing loop. | Fetch status and results together per request version. Record invalid output as a failed task. The panel and orchestrator tests cover both cases. |
| Authorization and revisions | Independent owner checks could diverge. Some design changes incremented the version, reversed it and incremented it again. | The API and services share an owner check. Design changes and idempotent replays share authorization. Specification edits advance revision and version together. |

## Maintenance guide

- Keep private data scoped to the signed-in user. The cache helpers in `miniapp/src/features/requests/project-cache.ts` update existing entries without repopulating a cleared cache.
- Keep review and proof actions in `DesignReview.tsx` and printing summaries in `PrintSummary.tsx`. Keep transport, retries and cache updates in the corresponding hooks.
- Run `npm run check` from `miniapp/` for formatting, lint, a type-checked production build, tests and the separate build that forces the mock flag on. The build guard rejects the preview adapter in production.
- Import HTTP test helpers from `backend/tests/api_helpers.py`, `printing_helpers.py` and `design_helpers.py`. The shared pytest fixtures probe the immutable worker image once per session. Each test still gets its own job directory and freshly seeded database state.
- Follow the [cloud verification guide](../operations/CODEX_CLOUD_M07.md) for disposable PostgreSQL, sandbox checks and API type generation. The browser harness requires a separate migrated database.

## Verification on 2026-12-14

| Check | Result |
| --- | --- |
| Backend with disposable PostgreSQL and the isolated worker | 510 tests passed with no skips. Alembic detected no pending schema changes. |
| Clean frontend install and `npm run check` | 128 tests passed. Formatting, ESLint, TypeScript, production build and mock exclusion passed. |
| Playwright Chromium | 11 tests passed, including the customer and owner dashboards at four viewport sizes. |
| HTTPS integration with FastAPI, PostgreSQL and PrusaSlicer | 20 flows passed. This run exercised actual slicing in the isolated worker. |
| Packaged API container with PostgreSQL | 19 flows passed. The cleanup command succeeded. The container harness leaves native analysis to the separate worker run. |
| Python and API contract checks | Ruff and mypy passed. The Python lock matched the runtime dependency export. Regenerated OpenAPI and TypeScript types matched the tracked files. |

The browser suites overlap. Their counts describe separate runs.

## Release boundaries

Ship the API before or alongside the Mini App so the launch comparison is active. Clients without a launch fingerprint retain cookie-based restoration. The UI restricts navigation by role. Resource permissions remain server-side and shared API permissions are unchanged.

The browser checks use synthetic signed launches. Real Telegram Android, iOS and Desktop sessions still need device testing for account changes, cookie persistence and file selection. The worker uses virtual profiles. Simulation pricing, orders and hardware remain subject to the existing release gates.
