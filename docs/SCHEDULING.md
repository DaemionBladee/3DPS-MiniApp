# Print scheduling · M11

The workshop can rehearse checkout, payment review and scheduling with zero physical machines. A simulation order never sends printer commands. Design stages skip this workflow.

## Set up the workshop

1. Configure the M06 simulation profiles and the [pricing policy](PRICING_POLICIES.md). Receive compatible filament in [Stock](INVENTORY.md).
2. In **Workshop → Print schedule → Printers**, choose **Add printer**. Give the virtual printer a unique name. Check its build dimensions and nozzle, choose the filament and enter the available hours. Times are shown in the device's local time zone and stored as absolute instants. Record why the shift is available.
3. Each virtual printer contributes one calendar shared by all compatible profiles. Add another printer only to simulate another independently available machine. The workshop supports 50 virtual printers and one editable shift per printer. A shift can last up to seven days and must end within the next 30 days. Allow 15 minutes for checkout before the first print.
4. Check **Calendar** for provisional and confirmed reservations. The utilization bar counts reserved seconds across the entire shift. Use **Edit shift** when the printer has no outstanding bookings.

## From checkout to the queue

| Step | What happens |
| --- | --- |
| Estimate | The server checks the whole order against current filament and free time. An estimate reserves nothing. |
| Customer checkout | The server locks and rechecks resources. Each item needs both enough matching stock and time for every copy. The provisional deadline is the earliest of 15 minutes, estimate expiry and checkout deadline. |
| Proof uploaded | A screenshot is evidence only. The owner checks the simulated bank transfer in **Orders**. Uploading evidence does not extend the deadline. |
| Payment verified | A valid booking becomes firm. The customer sees **Awaiting assignment**. A verified payment with insufficient resources stays credited and goes on hold. |
| Owner review | Open **Review assignment** from the order or select a paid print in **Queue**. Check the printer, copies, windows and estimated finish. Choose another available printer or an earliest start to recalculate. One selected printer must handle all copies. Automatic planning can split them. |
| Approval | Check the confirmation sheet, enter a decision note and confirm. The customer sees **Queued · simulation** and the planned time range. Printer identities, notes, other bookings and staff details stay private. |
| Reassignment | Before the first window starts, select a new plan and confirm the change. The previous decision, windows, owner and reason stay in history. A conflict requires reviewing the latest plan. |

The scheduler checks authoritative slice provenance, active profile, model, nozzle, build envelope, material and requested date. Requested dates use the end of the specified UTC day. Each copy must fit in one contiguous gap. The planner tries the most constrained items first and prefers earlier finishes. This conservative heuristic can decline a fit that requires a different packing order. Widen a shift or add capacity before retrying. The planned finish is an estimate, never a delivery guarantee.

## Loss and recovery

- **Maintenance** shows how many orders may be affected. Enter a reason to confirm. A calendar change since review blocks a stale confirmation. The entire affected order loses its time, including parallel windows on other printers.
- An unpaid order needs a fresh checkout. An already paid order moves to **On hold**, keeping the credit and outstanding firm filament. The owner can restore availability, use **Recheck & release** in Orders, then review a fresh assignment. Never request another transfer for a credited obligation.
- Keep the bot sweep running. It expires provisional reservations and checks maintenance, inactive profiles, missed approval deadlines and elapsed windows. Before production an elapsed booking goes to owner review. Once a [production run](PRODUCTION.md) exists, the owner must resolve its attempts. Expired windows block starting or resuming. Approval alone never completes work.
- Pausing a paid print releases the schedule. Cancellation or a refund request releases outstanding reservations under the [payment rules](STAGE_PAYMENTS.md). Usage requires a confirmed print with an approved, unexpired item assignment.

## Owner API

The following paths are relative to `/api/v1/owner`. All require an authenticated owner and simulation mode. Writes require CSRF, an idempotency key and a reason. Use the same key only for an identical retry.

| Method and path | Purpose |
| --- | --- |
| GET /printers | Model capabilities, virtual shifts, workload, calendar versions and read-only physical assets |
| POST /printers | Add a virtual printer and initial shift |
| POST /printers/shifts | Replace an idle shift or confirm maintenance against a reviewed version |
| GET /capacity-holds | Paginated provisional and firm calendar windows |
| GET /jobs | Paginated paid printing queue, including held orders |
| GET /jobs/{rid} | Proposed windows, alternatives, history and review token. Optional printer_id, start_at and history offset |
| POST /jobs/{rid}/assignments | Approve or replace the exact reviewed plan using order version, revision and token |

The job identifier here is the printing stage order ID. Production jobs and QC belong to M12. Scheduling state is derived independently of the M09 payment lifecycle. A confirmed paid print waits for an assignment until approval. Only approved rows yield a queued status. The server recomputes the plan inside the write transaction.

## Upgrade

Back up PostgreSQL, pause existing writers and ensure the migration role can install the trusted PostgreSQL extension `btree_gist` or have it preinstalled. Run `alembic upgrade head` and `alembic check` in the backend environment. Deploy matching API, bot and frontend builds together.

Revision `0011_scheduling` expires provisional M10 stock reservations and releases old fixture holds. It pauses previously confirmed prints for review while retaining paid credits and firm stock. Design orders are unaffected. Configure shifts, review held orders and approve new schedules. Downgrade is for an unused installation only. It refuses to discard scheduling history. Use a forward correction or a verified backup for populated systems.
