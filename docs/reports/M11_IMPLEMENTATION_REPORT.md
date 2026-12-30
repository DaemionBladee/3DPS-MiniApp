# M11 review · printer scheduling and owner approval

Implemented on `MiniApp` from `7f0203b`. See [setup, workflow and recovery](../guides/SCHEDULING.md). Existing migrations remain intact.

## Behavior and controls

- Checkout plans every print item before writing stock and time in the same transaction. Active M06 profiles on the same virtual printer share its capacity. Slicing provenance, build volume, nozzle, material, quantity, required date and available windows constrain the proposal. Separate copies can run in parallel. Design bypasses both reservations.
- The owner separately verifies payment and approves assignment. The dashboard opens a queue, calendar and printer list. Selecting a print shows compatible alternatives, earliest start, estimated finish and decision history. Confirmation sheets summarize the decision and require a note. Customers see only their scheduling status and approved time range in Orders.
- Booking, settlement, assignment and maintenance use the workshop transaction lock, row checks and PostgreSQL range exclusions. Reservation changes update the reviewed shift version. The server recomputes the approval token from the exact windows and checks the order version and decision revision. Released and superseded decisions retain their original metadata.
- Role, CSRF and idempotency checks apply to scheduling writes. Customer schedule requests, forged physical or live inputs, unpaid approval, stale plans and stale maintenance confirmations fail closed. Repeated payment evidence cannot authorize a schedule. Recording stock usage requires an unexpired approved assignment for that item.
- The bot reconciles expired, missed and invalid windows. A paid order retains credit and firm stock on loss. The owner can restore capacity and recheck before approving again. Missed approvals and elapsed simulations require review. There is no automatic print start or assumed completion.

## Schema and files

Migration `backend/alembic/versions/0011_scheduling.py` adds five tables described in the [data model](../DATA_MODEL.md), three half-open GiST exclusions using `btree_gist`, approval and history guards, the capacity-clock audit actor and a nullable legacy fixture link. The migration pauses unbooked paid prints for explicit recovery.

- Backend registration and contracts — `backend/alembic/env.py`, `backend/app/main.py`, `backend/app/api/{business,order_schemas,scheduling,scheduling_schemas}.py`, `backend/app/database/{business_models,payment_models,scheduling_models}.py`, `backend/openapi.json`.
- Services — `backend/app/services/{planning,capacity,scheduling,assignments,simulation_holds,orders,order_views,pricing,inventory,inventory_views}.py`, `backend/app/pricing/eligibility.py`, `backend/telegram_bot/quotations.py`.
- Interface — under `miniapp/src`, `app/App.tsx`, `pages/OwnerDashboard.tsx`, `styles.css`, `features/scheduling/{Schedule.tsx,Job.tsx,Dialogs.tsx,schedule.css,shared.ts}`, `features/inventory/Inventory.tsx`, `features/orders/{Orders.tsx,workflow.ts}`, `features/pricing/OwnerPricingWorkspace.tsx`, `features/quotations/shared.ts`, `lib/datetime.ts` and `lib/api/schema.d.ts`.
- Tests — `backend/tests/{conftest,scheduling_helpers,test_scheduling,test_inventory,test_migrations,test_orders}.py`, `miniapp/src/features/pricing/PricingPanel.test.tsx`, `miniapp/scripts/{order-integration,scheduling-integration,test-auth-integration}.mjs`.
- Guidance — `README.md` and `docs/{MASTER_ROADMAP,API_CONTRACTS,DATA_MODEL,FRONTEND_SPEC,INVENTORY,PRICING_POLICIES,STAGE_PAYMENTS,SCHEDULING,M11_IMPLEMENTATION_REPORT}.md`.

## Verification

The tests used disposable local PostgreSQL databases, a pinned Docker worker for native slicing and synthetic customer and owner accounts. Runs overlap and counts should be read separately.

| Check | Outcome |
| --- | --- |
| `alembic upgrade head`, `alembic check`, empty downgrade to `0010_inventory` and upgrade | Passed. No pending schema operations. A clone of the M10 test database retained the paid design confirmation and firm filament while placing the paid print on hold. |
| `pytest -q tests/test_migrations.py -k schedule_exclusions` | Passed. Adjacent windows fit and overlaps failed with SQLSTATE 23P01 for both indexes copied into an isolated temporary table. Populated downgrade refused and history survived. |
| `python -m pytest -q --tb=short` without worker | 508 passed, 30 native cases skipped on a fresh database. An earlier database with different immutable worker provenance was unsuitable for the worker-free run. |
| `pytest -q tests/test_scheduling.py tests/test_inventory.py tests/test_orders.py` with worker | 14 passed. Includes the last-slot race, expiry, simultaneous approval, idempotent retry, rejected edits, stale versions, reassignment, payment hold and recovery, privacy and usage guards. |
| `ruff check app alembic tests scripts telegram_bot ../worker`, `mypy app scripts ../worker telegram_bot` | Passed. 96 files type checked. All changed Python files pass the backend Ruff format check. The repository-wide format check flagged 14 untouched older files. |
| `python scripts/export_openapi.py`, `npm run generate:api` | Regeneration produced identical SHA-256 checksums for both artifacts. |
| `VITEST_MAX_WORKERS=1 npm run check` | Formatting, lint, type checks, Vite, 152 tests and the production mock exclusion check passed. |
| `pytest -q tests/test_analysis.py tests/test_pricing_api.py tests/test_quotations.py tests/test_worker_sandbox.py` with worker | 66 passed. Together the two worker-enabled groups covered the native cases skipped above, including slicer isolation and resource limits. |
| `pytest -q tests/test_scheduling.py` with the additional timer assertions | 4 passed. Two sweeps after an approved window ends produced one hold transition and retained the credit and filament. |
| `node scripts/test-auth-integration.mjs` against the production bundle | All 26 flows passed through Chromium, HTTPS, FastAPI, PostgreSQL and native slicing. M11 checked the shift, printer list, recommendation, approval sheet, calendar, queue, reassignment history and customer screen at 320, 375, 412, 768 and 1366 px. |
| `git diff --check` | Passed. |

## Design references and limits

The interface uses familiar Linear-style work queues, Google Calendar time blocks and Telegram-style back navigation and bottom sheets. Direct requests for the public reference documentation returned HTTP 403. These are design patterns from prior knowledge. Layout and interaction checks used our own application. No physical Telegram device or live bank was tested.

The simulation uses one bounded shift per virtual printer, a maximum of 50 printers and conservative scheduling with earliest-finish selection. Requested dates use UTC. These choices are described in the [guide](../guides/SCHEDULING.md). Deployment needs PostgreSQL extension support and a running reconciliation worker. There are no new runtime package dependencies.

The physical registry is read-only. Simulation cannot set a physical ID, and the current payment, profile and assignment guards reject live work. Physical enrollment, calibration and actual assignment require the hardware and release gates. No live quotation, automatic verification, Telegram Stars payment, printer control, production start or fulfillment was added.

## Next milestone

After owner review, M12 covers production attempts, failed prints and reprint approval, quantity-level QC, digital delivery and physical fulfillment. No M12 work is included.
