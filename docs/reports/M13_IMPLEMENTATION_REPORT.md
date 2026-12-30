# M13 implementation report

Branch `MiniApp` · Simulation only · [Operator guide](../guides/COMMUNICATIONS.md) · [API contracts](../API_CONTRACTS.md)

## Delivered workflows

- Customers and the owner have separate inboxes and private Telegram settings. Eligible quotation, design, payment, stock, scheduling, production, fulfillment and support events use the existing outbox. The owner can inspect failed alerts and confirm a retry without repeating the underlying business command.
- Each submitted request can have one private, versioned support conversation. Either participant can reply, resolve and reopen it. The owner can triage conversations waiting for a response. Order and quotation views link to the appropriate thread.
- The owner report defaults to live and requires an explicit switch to simulated data. Per-currency totals reconcile credits and processed refunds on a cash basis. Proof submissions and open reviews are separate counts. Material summaries include parts, waste, reprints and recorded costs.
- Server-generated correlation IDs link HTTP requests, audit events and delivery failures. Log messages and alert titles exclude support text, payment evidence and provider exception contents.

## Schema

Revision `0013_communications` follows `0012_production`. It creates `notification_preferences`, `notification_delivery_log`, `support_threads` and `support_messages`. It extends `audit_logs` with `correlation_id` and `notification_outbox` with read and delivery times, consecutive failures, last error, pending index and identity protection. Earlier revisions and financial identities remain unchanged. Reporting uses existing ledgers.

## Local validation

Runs overlap. The full backend run preceded the final M13 tests and refinements. Later focused runs exercised the changed workflows. All databases were disposable.

| Command or check | Result |
|---|---|
| Backend `python -m pytest -q --tb=short` | 547 passed in the earlier full run |
| Focused pytest on communications, production, inventory, quotation retries and manual design payment/refund | 21 passed |
| `pytest -q tests/test_communications.py` after adding history and recipient checks | 9 passed |
| `pytest -q tests/test_inventory.py::test_checkout_race_expiry_partial_usage_and_refund` after adding the low-stock assertion | Passed |
| `ruff check app alembic tests scripts telegram_bot ../worker` and Ruff formatting checks on changed Python files | Passed |
| `mypy app scripts telegram_bot ../worker` | Passed on 113 source files |
| `alembic upgrade head`, `alembic check`, downgrade to `0012_production` and re-upgrade | Passed on empty and populated M12 copies. The populated copy retained 13 pending quotation sends and suppressed two historical design sends. A separate populated M13 copy correctly refused downgrade |
| `python scripts/export_openapi.py` and `npm --prefix ../miniapp run generate:api` | Both regenerated files matched their SHA-256 checksums |
| Mini App `npm run check` | Formatting, lint, type checks, production build, 163 tests and mock exclusion passed |
| `npx playwright test` with system Chromium | 11 passed |
| `node scripts/test-auth-integration.mjs` with production build, HTTPS, FastAPI, PostgreSQL and pinned Docker test slicer | 28 M02–M13 workflows passed. Layout checks covered 320, 375, 412, 768 and 1366 px |

## Permissions, recovery and reconciliation

- Customer requests for owner reports, failures and requeues were denied. Another customer's support history, reply and read acknowledgement were denied. Requests without CSRF failed. The customer browser redirected away from owner reports.
- Concurrent replies against the same version yielded one success and one conflict. Exact replays preserved a single message. A forced outbox insert failure rolled back the conversation. Thirty-one messages paginated without overlap. Attempts to alter the event destination or erase message or delivery history failed.
- A simulated Telegram provider exercised rate limits, permanent rejection, six temporary failures, a confirmed requeue and competing workers. One worker sent the requeued event. Attempts left the request version unchanged. The private-chat payload used the correct owner link and excluded message contents. Muting alerts retained the inbox entry.
- An actual simulation ledger verified one credit despite command replay, then a full refund. Temporary SQL facts exercised currency separation and time boundaries without enabling other payment methods. Standalone waste was counted once. The failed print and two reprints reconciled to 0.33 g total including 0.03 g waste, with cost equal to the job ledger. Competing checkouts yielded a single priority notice for crossing the reorder point.

## Limits and next review

Delivery uses a single configured owner audience. A lost Telegram acknowledgement may produce a duplicate message. Screens poll while active. Report periods use rolling days. The report covers net receipts and material cost only. No real payment, Telegram Stars, automatic verification, binding offer or printer control was enabled. No real Telegram send, physical client, hosted CI or production deployment was tested. No known blocker remains for simulation review.

Stop for review before M14, the security, reliability and end-to-end staging audit.

## Changed files

- Root — `README.md`
- `backend` — `openapi.json`
- `backend/alembic` — `env.py`
- `backend/alembic/versions` — `0013_communications.py`
- `backend/app` — `main.py`
- `backend/app/api` — `business.py`, `communication_schemas.py`, `communications.py`
- `backend/app/core` — `correlation.py`
- `backend/app/database` — `business_models.py`, `communication_models.py`
- `backend/app/services` — `alerts.py`, `assignments.py`, `capacity.py`, `design.py`, `inbox.py`, `order_records.py`, `production.py`, `quotations.py`, `reports.py`, `requests.py`, `reservations.py`, `support.py`
- `backend/tests` — `test_communications.py`, `test_inventory.py`, `test_migrations.py`, `test_production.py`, `test_quotations.py`
- `docs` — `API_CONTRACTS.md`, `COMMUNICATIONS.md`, `DATA_MODEL.md`, `FRONTEND_SPEC.md`, `M13_IMPLEMENTATION_REPORT.md`, `MASTER_ROADMAP.md`, `QUOTATIONS.md`
- `miniapp/scripts` — `communications-integration.mjs`, `scheduling-integration.mjs`, `test-auth-integration.mjs`
- `miniapp/src` — `styles.css`
- `miniapp/src/app` — `App.tsx`
- `miniapp/src/components/layout` — `AppShell.tsx`
- `miniapp/src/features/communications` — `Communications.test.tsx`, `Notifications.tsx`, `Reports.tsx`, `Support.tsx`, `communications.css`, `desk.ts`, `shared.tsx`
- `miniapp/src/features/orders` — `Orders.tsx`
- `miniapp/src/features/quotations` — `ReviewPage.tsx`
- `miniapp/src/lib/api` — `schema.d.ts`
- `miniapp/src/pages` — `OwnerDashboard.tsx`
- `telegram_bot` — `quotations.py`
