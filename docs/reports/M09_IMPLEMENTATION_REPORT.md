# M09 implementation report

The MiniApp branch supports simulation orders for design and printing.
See the [operating guide](../guides/STAGE_PAYMENTS.md) for screen paths, steps, API
commands and transition rules. The implementation builds on `b94800b`.

## Review decisions

- Acceptance, order creation, obligation, audit events and command result commit
  together. A failed obligation insert rolls back acceptance. A valid MMK offer
  accepted before migration can be converted once by its customer.
- Both design and printing use MMK simulation policies. The owner records the
  workshop bank name, holder and account number under Orders. Each checkout
  is tied to a specific account version. An account change has no effect on
  transfers already in progress.
- Customers must attach a screenshot. Only a manual owner decision against the
  full amount and unique bank reference creates credit. There are no automatic
  verifications or Stars payments. Bank details and screenshots must be fictional.
  Live digital sales remain unavailable under Telegram payment rules.
- The owner verifies the full physical transfer and normalized reference in
  one command. A failed resource check after settlement retains the credit and
  records an owner hold. Resumption does not take another payment.
- Receipts are re-encoded, kept private and unique by their sanitized hash.
  This detects repeated files. It cannot establish that an image is genuine.
  Only invented payment details belong in the simulator.
- Paused and refunded designs cannot upload proofs, publish new versions,
  receive proof decisions or convert to printing. Previously stored prototype
  payment flags grant no authority. The prototype endpoint has been removed.

## Schema and migration

Use the backend's configured disposable PostgreSQL database for tests.
Run `alembic upgrade head` to apply `0008_stage_payments` and
`0009_manual_transfers`. The second migration adds `bank_accounts` and
`order_bank_accounts`, disables new provider events, and requires transfer
proof and owner verification. Historical XTR transactions remain read-only.
The first migration created `stage_orders`, `payment_obligations`,
`payment_attempts`, `sandbox_stars_events`, `payment_credits`, `payment_refunds`,
`order_events` and `simulation_holds`. Deferred balance checks protect
lineage and financial totals. The rollback guard refuses to discard orders.

## Changes by area

- Backend API and services implement customer checkout, owner verification,
  private receipts, history and stage release. The design and quotation
  contracts expose order presence. Readiness expects the new migration.
- The Mini App adds role-specific order navigation, review queues, order
  summaries, confirmation dialogs, recovery actions and links between quotes,
  orders and designs. The pricing screen prepares editable mock availability.
- The test harness exercises the design-to-print handoff. The worker image
  setup probe uses the same 60-second startup allowance as the backend test
  fixture. Processing limits remain unchanged.
- Exported OpenAPI and generated TypeScript contracts were refreshed.

## Limits and next review

No real Telegram device, external payment processor, actual bank transaction
or physical printer was used. All release and refund decisions apply to test
data only. M10 covers filament inventory and reservations. Capacity planning
remains M11 work. No launch settings have been changed.

## Verification

- `alembic upgrade head` and `alembic check` succeeded. A disposable copy of
  a populated 0008 database retained its XTR credit and pricing policy.
  The historical order showed no new actions or account information.
- `ruff check`, Ruff formatting on changed files, `mypy app scripts ../worker telegram_bot`,
  frontend lint, format and `npm run build` passed. OpenAPI and TypeScript
  contracts were regenerated.
- The payment tests cover a missing screenshot, malformed image, duplicate
  proof, concurrent transfer reference reuse, unauthorized review, missing
  account settings, version conflicts, a changed receiving account, rejected
  proof, expired reservations, incorrect amounts and refunds.
- The targeted PostgreSQL run used `python -m pytest -q` with test_orders,
  test_pricing_engine, test_pricing_api, test_quotations, test_design_intake,
  test_migrations and test_business_foundation. 199 of 200 tests passed.
  The remaining design refund test omitted the newly required refund
  reference. It passed separately after updating that test input.
- `VITEST_MAX_WORKERS=1 npm run test` passed 145 tests. The production
  artifact check passed. Playwright passed 11 navigation and role checks.
- `node scripts/test-auth-integration.mjs` passed 23 HTTPS flows using the
  production frontend, PostgreSQL, FastAPI and the isolated slicer. The
  customer and owner exercised bank setup, proof upload, manual review,
  design approval and separate print checkout in Chromium.

## File inventory

- `README.md`
- `backend/alembic/env.py`
- `backend/alembic/versions/0008_stage_payments.py`
- `backend/alembic/versions/0009_manual_transfers.py`
- `backend/app/api/business.py`
- `backend/app/api/design.py`
- `backend/app/api/design_schemas.py`
- `backend/app/api/order_schemas.py`
- `backend/app/api/orders.py`
- `backend/app/api/pricing_schemas.py`
- `backend/app/api/quotation_schemas.py`
- `backend/app/database/payment_models.py`
- `backend/app/database/pricing_models.py`
- `backend/app/main.py`
- `backend/app/pricing/configuration.py`
- `backend/app/pricing/policies.py`
- `backend/app/services/bank_accounts.py`
- `backend/app/services/design.py`
- `backend/app/services/design_files.py`
- `backend/app/services/order_records.py`
- `backend/app/services/order_views.py`
- `backend/app/services/orders.py`
- `backend/app/services/quotation_views.py`
- `backend/app/services/quotations.py`
- `backend/app/services/simulation_holds.py`
- `backend/openapi.json`
- `backend/scripts/process_tasks.py`
- `backend/tests/order_helpers.py`
- `backend/tests/test_design_intake.py`
- `backend/tests/test_migrations.py`
- `backend/tests/test_orders.py`
- `backend/tests/test_pricing_api.py`
- `backend/tests/test_pricing_engine.py`
- `backend/tests/test_quotations.py`
- `docs/API_CONTRACTS.md`
- `docs/DATA_MODEL.md`
- `docs/guides/DESIGN_INTAKE.md`
- `docs/FRONTEND_SPEC.md`
- `docs/reports/M09_IMPLEMENTATION_REPORT.md`
- `docs/MASTER_ROADMAP.md`
- `docs/PAYMENTS_COMPLIANCE.md`
- `docs/guides/PRICING_POLICIES.md`
- `docs/guides/QUOTATIONS.md`
- `docs/guides/STAGE_PAYMENTS.md`
- `docs/STATE_MACHINES.md`
- `miniapp/scripts/analysis-integration.mjs`
- `miniapp/scripts/design-integration.mjs`
- `miniapp/scripts/order-integration.mjs`
- `miniapp/scripts/pricing-integration.mjs`
- `miniapp/scripts/quotation-integration.mjs`
- `miniapp/scripts/test-auth-integration.mjs`
- `miniapp/src/app/App.tsx`
- `miniapp/src/components/layout/AppShell.tsx`
- `miniapp/src/features/design/DesignPage.test.tsx`
- `miniapp/src/features/design/DesignReview.tsx`
- `miniapp/src/features/design/test-fixtures.ts`
- `miniapp/src/features/orders/BankAccount.tsx`
- `miniapp/src/features/orders/Orders.test.tsx`
- `miniapp/src/features/orders/Orders.tsx`
- `miniapp/src/features/orders/PaymentDialog.tsx`
- `miniapp/src/features/orders/Screenshot.tsx`
- `miniapp/src/features/orders/orders.css`
- `miniapp/src/features/orders/prepareScreenshot.ts`
- `miniapp/src/features/orders/workflow.ts`
- `miniapp/src/features/pricing/OwnerPricingWorkspace.tsx`
- `miniapp/src/features/pricing/PricingPanel.test.tsx`
- `miniapp/src/features/pricing/PricingPanel.tsx`
- `miniapp/src/features/quotations/Editor.tsx`
- `miniapp/src/features/quotations/Quotations.tsx`
- `miniapp/src/features/quotations/ReviewPage.tsx`
- `miniapp/src/lib/api/schema.d.ts`
- `miniapp/src/styles.css`
