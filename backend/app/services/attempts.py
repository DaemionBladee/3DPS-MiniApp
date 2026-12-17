"""Assignment-bound production attempts and manual decisions about missing copies."""

from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.production_schemas import Proposal, Retry
from app.database.payment_models import StageOrder
from app.database.pricing_models import PricingEstimate
from app.database.production_models import Inspection, Job
from app.database.scheduling_models import Assignment, CapacityHold, VirtualPrinter
from app.pricing.policies import checksum
from app.services import capacity, planning, production_stock, reservations
from app.services.order_records import conflict
from app.services.quotations import clock
from app.services.simulation_holds import demand


@dataclass
class Attempt:
    assignment: Assignment
    hold: CapacityHold
    printer: VirtualPrinter
    job: Job | None
    inspection: Inspection | None

    @property
    def status(self) -> str:
        return self.job.status if self.job else "queued"

    @property
    def missing(self) -> int:
        if self.status in ("cancelled", "failed", "completed") and self.job:
            if self.inspection:
                return self.job.quantity - self.inspection.passed
            if not self.job.completed:
                return self.job.quantity
        return 0


async def attempts(db: AsyncSession, rid: UUID) -> list[Attempt]:
    rows = await db.execute(
        select(Assignment, CapacityHold, VirtualPrinter, Job, Inspection)
        .join(CapacityHold, CapacityHold.id == Assignment.hold_id)
        .join(VirtualPrinter, VirtualPrinter.id == Assignment.virtual_printer_id)
        .outerjoin(Job, Job.assignment_id == Assignment.id)
        .outerjoin(Inspection, Inspection.job_id == Job.id)
        .where(Assignment.order_id == rid, (Assignment.status == "approved") | Job.id.is_not(None))
        .order_by(Assignment.revision, Assignment.planned_start_at, Assignment.id)
    )
    return [Attempt(*r) for r in rows]


def valid(a: Attempt, tasks: list[planning.Task], now: datetime) -> bool:
    t = next((x for x in tasks if x.item == a.hold.order_item_id), None)
    return bool(
        t
        and a.assignment.status == "approved"
        and a.hold.status == "confirmed"
        and a.printer.status == "ready"
        and a.printer.material in ("both", t.material)
        and a.hold.profile_id == t.profile
        and a.printer.printer_model_id == t.model
        and a.hold.window_end > now
        and a.hold.window_end <= a.printer.window_end
        and a.hold.window_start >= a.printer.window_start
    )


async def initialize(
    db: AsyncSession, rows: list[Attempt], tasks: list[planning.Task], now: datetime
) -> None:
    counts: Counter[UUID] = Counter()
    numbers: Counter[UUID] = Counter()
    for a in rows:
        if not valid(a, tasks, now):
            raise conflict("invalid_plan", "Review the current assignment and active profile.")
        item = a.hold.order_item_id
        counts[item] += a.hold.quantity
        numbers[item] += 1
        a.job = Job(
            order_id=a.hold.order_id,
            assignment_id=a.assignment.id,
            item_id=item,
            status="queued",
            quantity=a.hold.quantity,
            attempt_number=numbers[item],
        )
        db.add(a.job)
    if not rows or counts != {t.item: t.quantity for t in tasks}:
        raise conflict("incomplete_plan", "Approve a complete schedule first.")
    await db.flush()
    for a in rows:
        assert a.job
        if a.job.attempt_number == 1:
            for use, spool in await production_stock.unlinked(db, a.job.order_id, a.job.item_id):
                production_stock.link(db, a.job, use.id, spool, use.grams + use.wasted_grams)
    await db.flush()


async def retire(db: AsyncSession, a: Attempt, user: UUID, reason: str) -> None:
    a.assignment.status = "released"
    a.hold.status = "released"
    await capacity.touch_calendars(db, [a.hold])
    capacity.event(db, a.hold.order_id, "released", user, reason, a.printer.id)
    await db.flush()


def retryable(rows: list[Attempt]) -> list[Attempt]:
    parents = {a.job.reprint_of_job_id for a in rows if a.job}
    busy = {a.hold.order_item_id for a in rows if a.status in ("queued", "running", "paused")}
    return [
        a
        for a in rows
        if a.job and a.missing and a.job.id not in parents and a.job.item_id not in busy
    ]


async def propose(
    db: AsyncSession, a: Attempt, tasks: list[planning.Task], estimate: PricingEstimate
) -> tuple[Proposal, planning.Slot, reservations.Need] | None:
    task = next((t for t in tasks if t.item == a.hold.order_item_id), None)
    if not task or not a.missing:
        return None
    now = await clock(db)
    earliest = now.replace(second=0, microsecond=0) + timedelta(minutes=5 - now.minute % 5)
    length = timedelta(seconds=a.missing * task.seconds)
    gaps = await planning.gaps(db, now, earliest)
    gap = min(
        (
            g
            for g in gaps
            if g.fits(task)
            and g.start + length <= g.end
            and (not task.required_by or (g.start + length).date() <= task.required_by)
        ),
        key=lambda g: (g.start, g.printer.id),
        default=None,
    )
    if not gap:
        return None
    slot = planning.Slot(task, gap.printer.id, gap.start, a.missing)
    item = next(i for i in demand(estimate)[1] if i.item == task.item)
    need = replace(
        item,
        grams=(item.grams * a.missing / task.quantity).quantize(
            Decimal(".001"), rounding=ROUND_CEILING
        ),
    )
    token = checksum(
        {
            "slot": [
                str(a.assignment.id),
                str(slot.printer),
                slot.start.isoformat(),
                slot.end.isoformat(),
                str(need.grams),
                slot.quantity,
            ]
        }
    )
    return (
        Proposal(
            quantity=a.missing,
            grams=need.grams,
            printer=gap.printer.display_name,
            start=slot.start,
            end=slot.end,
            token=token,
        ),
        slot,
        need,
    )


async def reprint(
    db: AsyncSession,
    order: StageOrder,
    rows: list[Attempt],
    a: Attempt,
    tasks: list[planning.Task],
    estimate: PricingEstimate,
    user: UUID,
    b: Retry,
) -> Job:
    if a not in retryable(rows) or not a.job:
        raise conflict(
            "invalid_retry", "Finish outstanding copies and inspect the previous attempt first."
        )
    now = await clock(db)
    await capacity.expire(db, now)
    plan = await propose(db, a, tasks, estimate)
    if not plan or plan[0].token != b.token:
        raise conflict("plan_changed", "Refresh and review the new printer window.")
    _, slot, need = plan
    if not await reservations.allocate(db, order, [need], slot.start, user):
        raise conflict("no_stock", "Receive compatible filament before approving this reprint.")
    [hold] = await capacity.book(db, order, [slot], slot.start, user)
    revision = await db.scalar(
        select(func.max(Assignment.revision)).where(Assignment.order_id == order.id)
    )
    assignment = Assignment(
        order_id=order.id,
        hold_id=hold.id,
        mode="simulation",
        virtual_printer_id=slot.printer,
        slicer_profile_id=slot.task.profile,
        planned_start_at=slot.start,
        planned_end_at=slot.end,
        assigned_by_owner_id=user,
        revision=(revision or 0) + 1,
        reason=b.reason,
        status="approved",
    )
    db.add(assignment)
    capacity.event(db, order.id, "reprint", user, b.reason, slot.printer)
    await db.flush()
    number = max(r.job.attempt_number for r in rows if r.job and r.job.item_id == need.item) + 1
    job = Job(
        order_id=order.id,
        assignment_id=assignment.id,
        item_id=need.item,
        status="queued",
        quantity=slot.quantity,
        attempt_number=number,
        reprint_of_job_id=a.job.id,
    )
    db.add(job)
    await db.flush()
    return job
