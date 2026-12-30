# M08 implementation report

The MiniApp branch now supports end-to-end simulation quotations. Work was based on 4307ed6. The review tree contains 22 modified and 19 new files, all unstaged. No commit, push, merge, deployment or commercial activation was performed. See [the operating guide](../guides/QUOTATIONS.md) for the complete command matrix, transition rules, schema, authorization, expiry and M09 handoff.

## Owner

The quotation desk orders outstanding work and displays server counts, search, stage, status, expiry and sorting controls. The review connects customer identity, available Telegram username, submission time, quantity, fulfillment and special requirements to the authenticated intake, file and analysis screens. The cost panel exposes M07 components, eligibility checks, original policy version and specification hash to the owner. Questions, reasoned rejection and draft preparation are available from the review. The draft editor handles units, additional services, delivery, notes, adjustment reasons and validity. Publication requires confirmation. Revisions retire the old offer and create another numbered draft.

## Customer

Customers see their own requests, replies and issued documents. The document presents business identity, number, version, dates, scope, quantities, prices, fees, total, simulated print time when available, notes and conditions. The decision follows the breakdown. Acceptance requires confirmation of the exact amount and version. Decline allows a reason. Asking a question retires the offer pending review. The history preserves previous documents. The API excludes private notes, drafts, rates, cost components and margins.

The responsive layout uses the existing typography, colors, role-based shell, Telegram BackButton, safe-area variables and button components. A compact inbox changes to a desktop list. Request details and cost review share the desktop workspace, with single-column mobile panels. Native confirmation dialogs support keyboard and Telegram dismissal. Failed or lost responses never produce early success. A retry retains the command key for the same payload.

## Technical changes

- Alembic 0007 adds quotations and quotation_reviews, referencing M07 pricing estimates, M03 service requests, users and audit logs. It extends audit actors and outbox delivery state. The readiness endpoint checks the new head. No previous migration changed.
- GET collection, GET request thread and POST command are available under both /api/v1/owner/quotations and /api/v1/quotations. The route selects the role-specific command schema. The authenticated principal, stage ownership, current sequence, version and pricing provenance are checked in the backend. All writes use the existing CSRF, origin, session, rate and command protections.
- The workflow moves from pending review through optional clarification and reply to draft, issued and accepted, declined, expired or superseded. Owner rejection closes a review. The journal and document triggers protect issued history. A partial unique index and request lock prevent multiple accepted versions. A matching audit is required at commit.
- M03 outbox events accompany submission, exchange of questions and replies, rejection, issuance, replacement, expiry and responses. The bot handles only private quotation messages. A failed provider call retries independently. Business decisions and notifications share one database transaction. The delivery test uses an asynchronous fake sender.
- Simulation only. M09 must atomically and idempotently materialize one stage order and one obligation from an eligible acceptance. There is no payment, printer, inventory or scheduling transition in M08.

## Verification

The initial full backend run had 512 passes and five failures. One readiness assertion expected the new schema to be recognized. Four intake regressions exposed replacement of the original request.submitted outbox event. The fix preserved the original event and added a dedicated owner alert. A targeted rerun passed all 12 selected tests. The final suite results below are independent of those partial runs.

| Check | Result |
|---|---|
| PostgreSQL and isolated worker, full pytest run | 519 passed in 549.27 seconds, no skips. Includes 510 existing regression tests and nine M08 tests. |
| Ruff and mypy | Passed, 74 Python sources type-checked |
| Migration and metadata | 0006 → 0007 → 0006 → 0007 passed on disposable PostgreSQL. Alembic found no drift. Populated downgrade was refused and preserved head. |
| Frontend npm run check | 136 tests in 11 files passed. Formatting, ESLint, TypeScript, build and production mock exclusion passed. |
| Playwright foundation | 11 passed using the existing local dev server and a separate production check server |
| Real HTTPS integration | 21 flows passed with the production React build, FastAPI, PostgreSQL and isolated PrusaSlicer |
| Packaged API | Docker build, migration, 20 browser flows and bounded upload cleanup passed. This variant leaves native slicing to the separate worker run. |

An additional timed PostgreSQL exercise ran two expiry sweeps concurrently. One recorded an expiry and one alert. A subsequent sweep did nothing. Re-exported OpenAPI and TypeScript contracts were byte-identical.

The quotation suite exercises signed sessions, cross-customer access denial, owner-only actions, CSRF and origin denial, mass assignment, precision, provenance changes, immutable SQL records, audit and outbox rollback, lost-response replay, stale versions, concurrent acceptance and competing draft edit/publication. The browser harness covers clarification, editing, publication, a customer question, a replacement version, acceptance and rejection of an unpriceable request. It measures overflow and dialog fit at 375 × 667, 393 × 852, 412 × 915, 768 × 1024 and 1366 × 900. The seven m08-*.png captures in miniapp/test-results are synthetic browser artifacts and are excluded from Git.

## Commands and test environment

The backend used Python 3.12, disposable PostgreSQL and the local pinned M06 worker image. The frontend used the installed Node 24 toolchain and Chromium. All browser accounts and model samples were synthetic.

- Backend checks ran with `python -m pytest -q`, `ruff check app tests alembic scripts ../worker telegram_bot` and `mypy app scripts ../worker telegram_bot`.
- Schema checks used `alembic upgrade head`, `alembic downgrade 0006_pricing_eligibility` and `alembic check`. Contract verification used `python scripts/export_openapi.py` and `npm run generate:api`.
- Frontend checks used `npm run check` and `playwright test` with a temporary configuration reusing the development server on port 5173.
- Real browser runs used `npm run test:auth-integration` and the same integration script with `TEST_CONTAINER_API=true` against the packaged backend. The two flow counts overlap.

## Limits and decisions for review

All offers require owner approval. Validity defaults to 30 minutes and cannot outlive the M07 estimate or UTC evaluation day. Real specification changes need a fresh intake because the existing submitted specification is immutable. The current stage is simulation-only, with separate MMK and integral XTR totals. There is no discount policy. The UI signals the next 15 minutes of expiry. A proactive Telegram reminder is outside this first delivery consumer. An ambiguous Telegram acknowledgement can lead to another alert on retry. No physical Telegram client, live Telegram delivery, real printer or commercial system was exercised.

## File map

- Backend implementation in backend/app/api/quotation_schemas.py, api/quotations.py, database/quotation_models.py, services/quotations.py and services/quotation_views.py. Registration and existing integrations in main.py, api/business.py, database/business_models.py and services/requests.py.
- Schema in backend/alembic/versions/0007_quotations.py and alembic/env.py. Generated artifacts in backend/openapi.json and miniapp/src/lib/api/schema.d.ts.
- Notification delivery in backend/telegram_bot/quotations.py, backend/telegram_bot/__main__.py and compose.yaml.
- UI in miniapp/src/features/quotations, app/App.tsx, components/layout/AppShell.tsx and features/pricing/PricingPanel.tsx.
- Tests in backend/tests/test_quotations.py, test_migrations.py, miniapp/src/features/quotations/Quotations.test.tsx, features/pricing/PricingPanel.test.tsx and miniapp/scripts/{quotation-integration,design-integration,test-auth-integration}.mjs.
- README, operating guide, API contracts, state machines, data model, frontend spec, roadmap and this report document the implementation.
