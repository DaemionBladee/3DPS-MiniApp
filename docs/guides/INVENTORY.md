# Filament inventory and reservations · M10

The owner manages stock from **Stock** at `/owner/inventory`. The ledger runs in simulation. Use test stock, supplier details and transfers. Stock availability never authorizes live payments or printer activity.

## Receiving and checking stock

1. Choose **Receive spool**. Choose **Opening stock** for an existing reel or **New purchase** for an incoming reel. Enter a unique label, shelf, brand, material, color, diameter, net filament grams and whole MMK cost. Enter empty reel weight separately if known. The optional supplier is reused by name. Leave contact blank to keep the existing contact.
2. Review the entry before posting. Each receipt creates one spool and one positive movement. Reusing its label fails even with a new command key. Purchase weight records the starting weight only.
3. Search by label, material, color, brand or location. **Available** is signed on-hand stock minus unexpired holds and outstanding firm reservations. Totals describe the whole workshop. The low-stock filter counts distinct variants. The dashboard alert opens the filtered list.
4. Open a spool at `/owner/inventory/{spoolId}`. **Edit minimum** sets the reorder point shared by all spools of that variant. Available weight at or below this value triggers the alert. The minimum on the receipt form is used only for new variants.
5. **Adjust stock** records a measured net weight, a correction in either direction, a return or unreserved waste. Count the filament still on the spool, including reserved stock, without the reel. Stocktake posts only the difference. An exact match still records the check. A count below reserved weight is blocked. Resolve affected reservations before reducing stock. Corrections require a new reasoned entry.
6. Check **Reservations** and **Stock history** for item and order references. Open the order to see payment state. Usage is available only for a confirmed simulation print with a firm reservation and an approved, unexpired [assignment](SCHEDULING.md) for the item. Enter part weight and waste separately. Never include the same waste in a second adjustment.

## Checkout and reconciliation

The current catalog offers standard PLA in white or black and PETG in black. Owners may record 1.75 or 2.85 mm spools. The current development profiles use 1.75 mm. Printing estimates take a conservative snapshot of available grams per material and color from the largest compatible brand pool. Historical fixture stock fields cannot supply filament. An estimate never reserves stock. A fresh estimate can reflect new stock, while an order's own reservation does not invalidate its source.

Checkout uses the authoritative slice for each item. The server multiplies filament grams by quantity and by one plus waste and support overhead fractions, then rounds up to 0.001 g. It matches exact material, color, diameter and standard grade, using earlier receipts first and keeping each item on one variant. Larger items are planned first. Multiple spools may supply the same item. If a plan cannot fit without mixing variants, the workshop must review it. There is no partial checkout.

Printing commands, inventory commands and the expiry sweep share a PostgreSQL transaction advisory lock. Allocation locks candidate spools in stable ID order, reads current balances and plans all items before posting. This deliberately serializes writes for one workshop. Reads use a repeatable snapshot. The next stock write or the bot sweep retires expired provisional reservations. Reads already exclude them by deadline. Firm reservations have no automatic timeout.

The earlier of 15 minutes, checkout deadline and estimate expiry bounds checkout. Uploading proof does not confirm payment. Manual verification records the credit and promotes the exact unexpired allocations atomically. If the resources are unavailable the order stays paid and on hold. **Recheck & release** can reserve fresh stock after the owner resolves the shortage. A pause preserves firm quantities, including partial usage. Cancellation or a refund request releases outstanding grams only. Design stages bypass stock and capacity entirely.

An immutable inventory event identifies actor, reason and time. Each usage event has one consumption record with the same ID and up to two negative ledger entries, one for part weight and one for waste. Only signed ledger entries change on-hand stock. Partial use reduces the outstanding reservation by the same combined weight. PostgreSQL checks initial credits, signed movement identity, balances and usage totals at commit. Once [production](PRODUCTION.md) starts, use the attempt to record additional usage. The first attempt for an item links any earlier consumption without another stock debit.

## Owner API

All paths below use `/api/v1/owner/inventory`. Owner authorization and simulation gates apply to every call. POSTs also require session, allowed Origin, CSRF, idempotency key and reason. Quantities are decimal strings in grams. Reuse the same key with the same body after uncertain delivery. For a version conflict, refresh and review before sending a new command.

| Method | Suffix | Purpose |
| --- | --- | --- |
| GET | base | Workshop totals and paginated spools. Supports search, low, limit and offset. |
| GET | /spools/{sid} | Receipt, active holds and event history. Use offset and allocation_offset independently. |
| POST | /spools | Receive one new, uniquely labeled spool. |
| POST | /adjustments | Stocktake, add, remove, return or waste against spool version. |
| POST | /usage | Part and waste against spool version and firm reservation ID. |
| POST | /minimum | Set the matching variant threshold against variant version. |

The generated OpenAPI and TypeScript contracts are authoritative for payloads. Customers see the checkout result and expiry only. Supplier, cost, labels, thresholds and internal history stay owner-only.

## Migration and recovery

Back up PostgreSQL, stop older API and bot writers, run `alembic upgrade head` from the backend and deploy matching API, bot and Mini App builds together. Revision `0010_inventory` seeds catalog materials without inventing stock. It releases legacy fixture holds and moves previously confirmed prints to an audited hold. Verified credits are retained. Enter opening stock, configure current simulated printer time and review affected orders before resuming. Unpaid customers can reserve again.

An empty installation can downgrade to `0009_manual_transfers`. Downgrade refuses to erase inventory events or migration holds. For a populated system use a forward fix or restore a verified consistent backup under maintenance. Live payments, binding offers, physical printer onboarding and job execution remain disabled. See [M11 scheduling](SCHEDULING.md) for virtual shifts and owner approval.
