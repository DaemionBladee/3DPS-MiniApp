# M12 implementation report

Branch `MiniApp` · Simulation only · [Operator guide](../guides/PRODUCTION.md)

## Scope and decisions

The owner can start, pause, resume, cancel, fail and finish approved print attempts. Each attempt records completed quantities, actual material, waste, cost and optional failure downtime. A customer sees their own order progress, passed quantities, timestamped milestones and shared instructions. Private equipment, cost, inspection and decision data remain on owner routes.

- **Partial output.** The owner classifies every completed copy exactly once. A failed two-copy job with one acceptable copy needs one replacement. A rejected replacement needs another explicit decision. Each attempt retains the original evidence. Every ordered item must reach its own target before packing.
- **Recovery.** A failure never schedules a reprint. A server-calculated proposal ties the missing quantity to a printer, time and material requirement. Approval revalidates the proposal under lock and books capacity and stock in one transaction. A stopped shortfall can instead enter the existing full test refund flow.
- **Handover.** Pickup and carrier shipping require separate dispatch details, handover and closure. Design can complete without a shipment, printer or spool. A downloadable model requires a paid stage, its agreed rights and the customer's exact approved version. Manufacturing-only completion leaves the approved version available for a linked print request.
- **Review UI.** Owner decisions use a shared accessible dialog with an order summary, reason, pending state and retry handling. The customer has a separate status view. Early proofs can be preview-only. The last permitted proof requires a model in the Mini App to prevent exhausting revisions without a deliverable.

## Database and API

Revision `0012_production` follows `0011_scheduling`. It adds `production_runs`, `production_jobs`, `production_events`, `job_usage`, `quality_inspections`, `deliveries` and `design_deliveries`. Previous revisions remain unchanged. The run version advances independently of the payment order. Unique constraints, stage checks, append-only records and deferred integrity checks supplement the service transition rules.

Owner board, detail and decision routes live under `/api/v1/owner/production`. Existing order, design, stock and calendar projections supply the corresponding status, links and permissions. See [contracts](../API_CONTRACTS.md) for schema links.

## Validation

Local checks used disposable PostgreSQL databases, the pinned Docker test slicer, a production frontend and system Chromium. Test totals below overlap.

| Check | Outcome |
| --- | --- |
| Backend `python -m pytest -q --tb=short` | 543 passed before the final refinements |
| Focused pytest for inventory, production, orders, scheduling, design intake and migrations | 55 passed after correcting an ambiguous reservation join caught by the regression run |
| Expanded `tests/test_production.py` | 8 passed including standalone delivery, combined agreements with and without file rights, preview-only denial, missing payment, partial failure and retries, shipping, and cancellation with refund |
| Ruff lint and changed-file format check, mypy | Passed, including 105 files checked by mypy |
| Alembic upgrade, schema check, empty downgrade and re-upgrade | Passed. An M11 database copy retained 2 orders, 1 consumption, 2 assignments, 2 credits and 6 uploads. A populated M12 copy refused downgrade as intended |
| OpenAPI export and `npm run generate:api` | Repeat generation matched both SHA-256 checksums |
| Mini App `npm run check` | Formatting, ESLint, TypeScript, Vite, Vitest and production mock exclusion passed. The final proof-form refinement was checked separately with the same lint, type, test and production checks. All 160 frontend tests passed |
| Playwright foundation suite | 11 passed, including mobile navigation, role boundaries and themes |
| `node scripts/test-auth-integration.mjs` | 27 real-stack workflows passed across M02–M12. The production walkthrough checks 320, 375, 412, 768 and 1366 px layouts |

Authorization tests cover customer denial on owner reads and commands, cross-customer order and file denial, unapproved versions, late uploads and payment gates. Concurrent approvals for the same shortfall produce one reprint. Exact retries return the original result. Stale writes, excessive weight, duplicate output, invalid QC totals, premature handover and mutation of protected history fail. Browser tests exercise calendar and stock navigation, failure, reprint, inspection, pickup, customer privacy and manufacturing-only completion. Shipping and entitled model delivery are covered at the API layer. Frontend unit tests also verify the download action, failure feedback and final-proof rule. The full browser walkthrough predates the last interim-proof form refinement.

## Limits and next review

No real payments, printer controls or live obligations were enabled. No physical Telegram device or hosted CI validation was performed. Pre-production usage is attributed to the first attempt per item. Each replacement needs one compatible time window. [Deployment and limits](../guides/PRODUCTION.md#deployment-and-limits) covers these assumptions and rollback. No implementation blocker remains for simulation review.

M13 is notifications, support and reporting. It remains outside this change.

## Changed files

- Repository root — `README.md`
- `backend` — `openapi.json`
- `backend/alembic` — `env.py`
- `backend/alembic/versions` — `0012_production.py`
- `backend/app` — `main.py`
- `backend/app/api` — `business.py`, `design_schemas.py`, `order_schemas.py`, `production.py`, `production_schemas.py`, `progress.py`, `scheduling_schemas.py`
- `backend/app/database` — `production_models.py`
- `backend/app/services` — `assignments.py`, `attempts.py`, `capacity.py`, `design.py`, `design_delivery.py`, `design_files.py`, `inventory.py`, `inventory_views.py`, `order_views.py`, `orders.py`, `production.py`, `production_stock.py`, `production_views.py`, `scheduling.py`
- `backend/tests` — `design_helpers.py`, `printing_helpers.py`, `test_design_intake.py`, `test_migrations.py`, `test_orders.py`, `test_production.py`
- `docs` — `API_CONTRACTS.md`, `DATA_MODEL.md`, `DESIGN_INTAKE.md`, `FRONTEND_SPEC.md`, `INVENTORY.md`, `M12_IMPLEMENTATION_REPORT.md`, `MASTER_ROADMAP.md`, `PRODUCTION.md`, `SCHEDULING.md`, `STAGE_PAYMENTS.md`
- `miniapp/scripts` — `design-integration.mjs`, `production-integration.mjs`, `scheduling-integration.mjs`, `test-auth-integration.mjs`
- `miniapp/src/app` — `App.tsx`
- `miniapp/src/components/ui` — `DecisionSheet.tsx`
- `miniapp/src/features/design` — `DesignForms.tsx`, `DesignReview.tsx`, `PublishForm.test.tsx`, `test-fixtures.ts`
- `miniapp/src/features/inventory` — `Inventory.tsx`
- `miniapp/src/features/orders` — `Orders.tsx`
- `miniapp/src/features/production` — `Production.tsx`, `Review.tsx`, `Tracker.test.tsx`, `Tracker.tsx`, `production.css`, `work.test.ts`, `work.ts`
- `miniapp/src/features/scheduling` — `Dialogs.tsx`, `Job.tsx`, `Schedule.tsx`
- `miniapp/src/lib/api` — `schema.d.ts`
- `miniapp/src/pages` — `OwnerDashboard.tsx`
