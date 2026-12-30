# Production, inspection and handover · M12

**Simulation only.** A start records a workshop decision against an approved virtual assignment. It cannot contact a machine. Payment remains a separate, manually verified test transfer. There are no live quotes, charges, machine controls or carrier integrations.

## Work through an order

1. For printing, verify the [order](STAGE_PAYMENTS.md), check [material](INVENTORY.md) and approve the [schedule](SCHEDULING.md). For design, verify that stage's payment and check the agreed scope. Design has no printer or stock requirement.
2. Open **Workshop → Production & delivery**. Active work and completed orders have separate lists. Open an order to check the customer, quantity, assigned windows, spool labels and progress. Calendar and stock links lead back to work already in progress.
3. Choose **Start simulation**. Pause and resume if necessary. To abandon a running job, pause it and cancel the attempt. To record a partial batch, use **Report failure** and enter finished copies, measured part weight, waste, optional downtime and a private decision note. A failure before any material is used can record zero copies and zero grams.
4. Choose **Record output** only when the entire assigned batch is finished. Enter additional measured grams to three decimal places. The app rejects usage above the remaining reservation. Previous item usage recorded before production appears on the item's first attempt. Each movement counts once. The workshop allocates usage across the item's firm reservations in purchase order and releases the remainder after its last active attempt ends.
5. Inspect every batch with finished copies, including partial failures. Passed, rejected and rework counts must add up to the completed quantity. The inspection is permanent. Only passed units count toward fulfillment.
6. When copies are missing, review the proposed replacement quantity, printer, window and stock. **Approve reprint** books a new attempt. It requires a separate start. If a slot changes, refresh and review again. If the order cannot be completed, finish reconciling all attempts and inspections. The owner can then open the stopped order and request a full test refund.
7. When **every item** reaches its ordered quantity, start packing. For pickup, share a location and hours. For shipping, share carrier and tracking details. These fields are customer-visible. Confirm handover or delivery separately and then complete the order. Shipping alone does not close an order.

The customer opens **Orders** to see the latest recorded status, QC totals, milestone times and shared instructions. The timeline shows the latest record for each phase. No clock estimates machine progress. Printer identity, stock, costs, failures, downtime and decision notes stay in the owner workspace.

## Design handoff

Attach the validated final model to the proof before seeking final approval. A preview alone cannot be handed over. The owner reviews the paid scope, exact approved version and model before confirming. A customer with agreed download rights can then download the approved file from the original design order. The authenticated download checks the requester, stage credit, agreed scope, immutable version, release and file identity.

Standalone design requires digital rights. A combined manufacturing-only agreement closes the design without a download. A combined agreement including digital rights uses the same protected release as standalone design. The project keeps its approved version for the separate linked print request. Completing either stage cannot pay for, ship or complete the other.

## API and safeguards

All routes below use the existing authenticated API under `/api/v1`.

| Owner route | Result |
| --- | --- |
| `GET /owner/production?closed=false&offset=0&limit=20` | Active or completed board |
| `GET /owner/production/{rid}?offset=0` | Stage order, progress, attempt history, available replacement proposals and a page of private decisions |
| `POST /owner/production/{rid}` | Record one decision and return the new production version and phase |

Use the stage order ID for `rid`. Writes require the existing origin and CSRF checks, an idempotency key, current production version (initially zero), reason and one typed action. See [OpenAPI](../../backend/openapi.json) for exact fields. Retry uncertain requests with the same key and body. Refresh on a conflict. The owner cannot submit a customer ID, replacement quantity, machine override, arbitrary model ID or a live mode.

- Attempt commands use the assignment ID. Actions are `start`, `pause`, `resume`, `cancel`, `finish`, `fail`, `inspect` and `reprint`. A reprint requires the reviewed proposal token. The server recalculates the window and quantity and reserves fresh stock and capacity atomically.
- Handover actions are `prepare`, `dispatch`, `handover` and `close`. Only dispatch accepts public details. Design uses `release_design` with the exact approved version ID.
- Customer order details contain a separate `progress` projection. File retrieval uses the existing private `GET /files/{id}/download` route. A print copy never grants a separate design download.

## Deployment and limits

Apply `alembic upgrade head` from the backend before deploying the API and rebuilt Mini App. Revision `0012_production` adds seven tables and preserves previous assignments, consumption, payments and uploads. It creates no historical completions. Downgrade to `0011_scheduling` is guarded against erasing runs. Back up the database and private storage together before rollout.

Simulation permits rehearsing a future, unexpired slot. Windows use local display time. Each replacement needs a single compatible window by the requested UTC date, starting no earlier than the next five-minute boundary. The app does not automatically split a replacement across machines. Stock shortages require replenishment. Previously recorded usage for a split batch cannot be attributed more finely than the first attempt for that item. Owners confirm handover manually. Telegram device acceptance and live operation remain separate release gates.
