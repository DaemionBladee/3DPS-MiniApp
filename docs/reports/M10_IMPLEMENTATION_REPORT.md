# M10 implementation report

The MiniApp branch now connects printing estimates, checkout and manual verification to a spool ledger. The [operating guide](../guides/INVENTORY.md) covers receiving, reconciliation, reservation rules, API fields and upgrade steps.

## Scope and decisions

- The owner can receive and label spools, check low variants, review a stocktake, record corrections and returns, and account for part weight and waste. Every change has a reason and an immutable event. Repeated submissions with the same command key return the original result. A stale version cannot overwrite a newer count.
- Only owners can access inventory. Customers see the reservation status and deadline at checkout. Manual payment verification remains mandatory. An independent design order requires no filament.
- Each print item may draw from several spools of one matching variant. This avoids silently mixing brands. The allocator plans larger items first and can decline a combination that would need manual reassignment. The single-workshop transaction lock favors predictable stock integrity over parallel write throughput.
- Stock is measured in grams at 0.001 g precision. An opening balance or purchase contributes exactly one credit. Reservation, release and expiry do not post physical movements. A single usage event ties the consumption record to the signed part and waste entries.
- Migration `0010_inventory` creates `materials`, `material_variants`, `suppliers`, `filament_spools`, `inventory_events`, `inventory_movements`, `material_reservations` and `material_consumptions`. It also adds the inventory migration audit actor. Earlier migrations are unchanged.

## Files by area

- Database and API under `backend` include `alembic/env.py`, `alembic/versions/0010_inventory.py`, `app/database/{business_models,inventory_models}.py`, `app/main.py`, `app/api/{business,inventory,inventory_schemas}.py` and `openapi.json`.
- Business logic lives in `backend/app/services/{inventory,inventory_views,stock_levels,reservations,simulation_holds,orders,pricing}.py`, `backend/app/pricing/eligibility.py` and the existing expiry loop in `backend/telegram_bot/quotations.py`.
- Mini App changes under `miniapp/src` include `app/App.tsx`, `components/layout/AppShell.tsx`, `pages/OwnerDashboard.tsx`, `styles.css`, `lib/api/schema.d.ts`, `features/inventory/{Inventory.tsx,StockDialog.tsx,stock.ts,inventory.css}`, `features/orders/{Orders.tsx,PaymentDialog.tsx,workflow.ts}` and `features/pricing/OwnerPricingWorkspace.tsx`.
- Tests live in `backend/tests/{conftest,inventory_helpers,order_helpers,test_inventory,test_migrations,test_orders}.py`, `miniapp/src/features/auth/AuthProvider.test.tsx` and `miniapp/scripts/{inventory-integration,order-integration,test-auth-integration}.mjs`.
- The README, roadmap, API contracts, data model, frontend specification, pricing and stage payment guides now point to the implemented inventory workflow.

## Validation

- On disposable PostgreSQL, `alembic upgrade head`, `alembic check`, an empty downgrade to `0009_manual_transfers` and re-upgrade succeeded. A separate database seeded using the M09 code retained the verified credit on upgrade, moved its confirmed print to owner hold and released both legacy capacity holds. A pending verification stayed under review.
- `ruff check app alembic tests scripts telegram_bot ../worker` passed. `mypy app scripts telegram_bot ../worker` passed across 89 files. Running `python scripts/export_openapi.py` and `npm run generate:api` reproduced both generated files byte for byte.
- `python -m pytest -q --tb=short` with the isolated slicer image initially passed 532 tests and failed the schema-readiness assertion. The readiness endpoint still expected the M09 revision when that process started. The corrected endpoint passed its rerun. A separate run of `tests/test_inventory.py tests/test_orders.py tests/test_pricing_api.py` passed all 25 tests.
- The final 49-test business and populated migration guard run passed, including the readiness test. A six-test rerun of inventory and printing checkout passed after narrowing spool locks to compatible materials and adding wrong-color, wrong-diameter and cancellation cases.
- Two customers using different sessions raced for the last grams across two spools. One checkout succeeded and the other returned 409. The rejected checkout succeeded after expiry. The tests cover overspending, paused usage, duplicate credit protection, partial usage, retries, full exhaustion, release on refund, immutable events, CSRF, customer denial and design-stage isolation.
- `VITEST_MAX_WORKERS=1 npm run check` passed formatting, lint, TypeScript, production build, all 152 frontend tests and the production artifact guard.
- `node scripts/test-auth-integration.mjs` ran the production bundle over HTTPS with FastAPI, PostgreSQL, Chromium and the isolated slicing worker. All 25 flows passed. Inventory coverage includes receiving, stocktake, uninterrupted search input, low-stock filtering, item reservation after manual verification, partial usage and waste. Responsive checks use 320, 375, 412, 768 and 1366 px widths.

## Release boundary

Browser tests used synthetic Telegram launches and bank details. No physical Telegram device, bank transfer or printer was used. Inventory records are simulation-only. Binding offers, live checkout, automated payment verification and production remain disabled. M11 covers printer-class capacity holds, scheduling and owner assignment after review.
