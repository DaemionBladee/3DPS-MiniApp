"""Order-level simulation queue. Only manual approval creates printer assignments."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.scheduling_schemas import (
    ApprovePlan,
    CapacityInfo,
    Decision,
    HoldPage,
    JobPlan,
    QueuePage,
    QueueRow,
    ScheduleResult,
    Window,
)
from app.database.analysis_models import SlicerProfile
from app.database.business_models import ServiceRequest
from app.database.models import User
from app.database.payment_models import Credit, Obligation, StageOrder
from app.database.pricing_models import PricingEstimate
from app.database.production_models import Run
from app.database.scheduling_models import Assignment, CapacityHold, VirtualPrinter
from app.pricing.policies import checksum
from app.services import alerts, capacity, planning, reservations, scheduling
from app.services.order_records import conflict
from app.services.orders import load
from app.services.quotation_views import requirements
from app.services.quotations import clock
from app.services.simulation_holds import demand


def title(request: ServiceRequest) -> str:
    items = requirements(request)
    return (items[0].description[:100] if items else "") or "Printing request"


async def queue(db: AsyncSession, user: User, limit: int, offset: int) -> QueuePage:
    windows = (
        select(
            CapacityHold.order_id,
            func.min(CapacityHold.window_start).label("start"),
            func.max(CapacityHold.window_end).label("end"),
            func.sum(CapacityHold.quantity).label("qty"),
            func.count(Assignment.id).label("assigned"),
        )
        .outerjoin(
            Assignment, (Assignment.hold_id == CapacityHold.id) & (Assignment.status == "approved")
        )
        .where(CapacityHold.status == "confirmed")
        .group_by(CapacityHold.order_id)
        .subquery()
    )
    rows = await db.execute(
        select(
            StageOrder,
            ServiceRequest,
            User.display_name,
            windows.c.start,
            windows.c.end,
            windows.c.qty,
            windows.c.assigned,
        )
        .select_from(StageOrder)
        .join(ServiceRequest, ServiceRequest.id == StageOrder.id)
        .join(Obligation, Obligation.id == StageOrder.id)
        .join(User, User.id == StageOrder.customer_id)
        .outerjoin(windows, windows.c.order_id == StageOrder.id)
        .where(
            ~StageOrder.id.in_(select(Run.order_id)),
            StageOrder.stage == "printing",
            StageOrder.mode == "simulation",
            StageOrder.status.in_(("confirmed", "on_hold")),
            Obligation.status == "paid",
            User.id != user.id,
        )
        .order_by((windows.c.assigned > 0).asc().nullsfirst(), windows.c.start, StageOrder.id)
        .limit(limit + 1)
        .offset(offset)
    )
    result = [
        QueueRow(
            order_id=o.id,
            title=title(r),
            customer=name,
            state="on_hold"
            if o.status == "on_hold"
            else "queued"
            if assigned
            else "awaiting_assignment",
            start=start,
            end=end,
            quantity=qty or 0,
        )
        for o, r, name, start, end, qty, assigned in rows
    ]
    return QueuePage(items=result[:limit], more=len(result) > limit)


async def holds(db: AsyncSession, limit: int, offset: int) -> HoldPage:
    now = await clock(db)
    rows = await db.execute(
        select(CapacityHold, VirtualPrinter.display_name, SlicerProfile.key, Run.order_id)
        .outerjoin(Run, Run.order_id == CapacityHold.order_id)
        .join(VirtualPrinter, VirtualPrinter.id == CapacityHold.lane_id)
        .join(SlicerProfile, SlicerProfile.id == CapacityHold.profile_id)
        .where(
            (CapacityHold.status == "confirmed")
            | ((CapacityHold.status == "held") & (CapacityHold.expires_at > now))
        )
        .order_by(CapacityHold.window_start, CapacityHold.id)
        .limit(limit + 1)
        .offset(offset)
    )
    items = [
        CapacityInfo(
            order_id=h.order_id,
            item_id=h.order_item_id,
            printer_id=h.lane_id,
            printer=name,
            profile=key,
            quantity=h.quantity,
            start=h.window_start,
            end=h.window_end,
            status=h.status,
            in_production=bool(run_id),
            expires_at=h.expires_at if h.status == "held" else None,
        )
        for h, name, key, run_id in rows
    ]
    return HoldPage(items=items[:limit], more=len(items) > limit)


async def history(db: AsyncSession, rid: UUID, offset: int) -> list[Decision]:
    rows = await db.execute(
        select(
            Assignment,
            CapacityHold,
            VirtualPrinter.display_name,
            SlicerProfile.key,
            User.display_name,
        )
        .join(CapacityHold, CapacityHold.id == Assignment.hold_id)
        .join(VirtualPrinter, VirtualPrinter.id == Assignment.virtual_printer_id)
        .join(SlicerProfile, SlicerProfile.id == Assignment.slicer_profile_id)
        .join(User, User.id == Assignment.assigned_by_owner_id)
        .where(Assignment.order_id == rid)
        .order_by(Assignment.revision.desc(), Assignment.planned_start_at, Assignment.id)
        .limit(21)
        .offset(offset)
    )
    return [
        Decision(
            revision=a.revision,
            owner=owner,
            reason=a.reason,
            status=a.status,
            approved_at=a.approved_at,
            item_id=h.order_item_id,
            printer_id=h.lane_id,
            printer=name,
            profile=key,
            quantity=h.quantity,
            start=a.planned_start_at,
            end=a.planned_end_at,
        )
        for a, h, name, key, owner in rows
    ]


async def propose(
    db: AsyncSession,
    user: User,
    rid: UUID,
    printer_id: UUID | None,
    start_at: datetime | None,
    offset: int = 0,
) -> tuple[JobPlan, list[planning.Slot]]:
    stage = await load(db, rid, user, True)
    order = stage.order
    if await db.get(Run, rid):
        raise conflict("production_started", "Manage this order in Production.")
    request = await db.get(ServiceRequest, rid)
    customer = await db.get(User, order.customer_id)
    if (
        not request
        or not customer
        or order.stage != "printing"
        or stage.due.status != "paid"
        or order.status not in {"confirmed", "on_hold"}
        or not await db.get(Credit, rid)
    ):
        raise conflict("payment_required", "Only verified, paid print orders can be scheduled.")
    prior = await history(db, rid, offset)
    revision = (
        await db.scalar(select(func.max(Assignment.revision)).where(Assignment.order_id == rid))
        or 0
    )
    assigned = await db.scalar(
        select(Assignment.id)
        .where(Assignment.order_id == rid, Assignment.status == "approved")
        .limit(1)
    )
    state: Literal["on_hold", "queued", "awaiting_assignment"] = (
        "on_hold" if order.status == "on_hold" else "queued" if assigned else "awaiting_assignment"
    )
    result = JobPlan(
        order_id=rid,
        order_version=order.version,
        revision=revision,
        customer=customer.display_name,
        title=title(request),
        state=state,
        token=None,
        proposed=[],
        options=[],
        history=prior[:20],
        more_history=len(prior) > 20,
        message="Review this order and recheck its resources before scheduling.",
    )
    estimate = await db.get(PricingEstimate, stage.quote.estimate_id)
    if (
        state == "on_hold"
        or not stage.hold
        or stage.hold.status != "firm"
        or not estimate
        or not stage.quote.approved_by
        or request.status == "cancelled"
        or request.revision != estimate.request_revision
        or request.canonical_spec_sha256 != estimate.spec_sha256
    ):
        return result, []
    tasks = await planning.requirements(db, estimate.source_snapshot)
    held = await capacity.current(db, rid)
    now = await clock(db)
    if assigned and any(h.window_start <= now for h in held):
        result.message = "The approved window has started. See assignment history for the schedule."
        return result, []
    if not await capacity.check(db, tasks, held, now, stage.hold):
        result.message = "The reserved time or profile is no longer available. Put the order on hold and recheck it."
        return result, []
    _, stock = demand(estimate)
    if not await reservations.verify_stock(db, order, stock, stage.hold, None, resume=True):
        return result, []
    by_item = {task.item: task for task in tasks}
    original = [
        planning.Slot(by_item[h.order_item_id], h.lane_id, h.window_start, h.quantity) for h in held
    ]
    earliest = start_at or min(h.window_start for h in held)
    free = await planning.gaps(db, now, earliest, rid)
    fleet = await scheduling.fleet(db)
    result.options = [p for p in fleet.printers if planning.plan(tasks, free, p.id)]
    slots = planning.plan(tasks, free, printer_id) if printer_id or start_at else original
    if not slots or earliest <= now:
        result.message = "No compatible window fits this selection. Try another shift."
        return result, []
    names = {p.id: p.name for p in fleet.printers}
    keys = dict(
        (
            await db.execute(
                select(SlicerProfile.id, SlicerProfile.key).where(
                    SlicerProfile.id.in_({t.profile for t in tasks})
                )
            )
        ).all()
    )
    result.proposed = [
        Window(
            item_id=s.task.item,
            printer_id=s.printer,
            printer=names[s.printer],
            profile=keys[s.task.profile],
            quantity=s.quantity,
            start=s.start,
            end=s.end,
        )
        for s in slots
    ]
    if assigned and slots == original:
        result.message = (
            "This schedule is approved. Choose another printer or start time to reassign."
        )
    else:
        result.message = "Build size, nozzle, filament and active profile match. Times account for other reservations."
        result.token = checksum(
            {
                "order": str(rid),
                "version": order.version,
                "revision": revision,
                "windows": [w.model_dump(mode="json") for w in result.proposed],
            }
        )
    return result, slots


async def approve(db: AsyncSession, user: User, rid: UUID, b: ApprovePlan) -> ScheduleResult:
    await capacity.expire(db, await clock(db))
    plan, slots = await propose(db, user, rid, b.printer_id, b.start_at)
    if (
        not plan.token
        or b.token != plan.token
        or b.order_version != plan.order_version
        or b.revision != plan.revision
    ):
        raise conflict(
            "calendar_changed", "The schedule changed. Review the latest recommendation."
        )
    order = await db.get(StageOrder, rid)
    assert order
    rows = await capacity.current(db, rid)
    if b.printer_id or b.start_at or plan.revision:
        await capacity.release(db, rid, user.id, b.reason, supersede=True)
        rows = await capacity.book(db, order, slots, await clock(db), user.id)
    revision = plan.revision + 1
    for row in rows:
        db.add(
            Assignment(
                order_id=rid,
                hold_id=row.id,
                mode="simulation",
                virtual_printer_id=row.lane_id,
                slicer_profile_id=row.profile_id,
                planned_start_at=row.window_start,
                planned_end_at=row.window_end,
                assigned_by_owner_id=user.id,
                revision=revision,
                reason=b.reason,
                status="approved",
            )
        )
    await alerts.notify(db, rid, order.customer_id, user.id, "work.scheduled", revision)
    capacity.event(db, rid, "assigned" if not plan.revision else "reassigned", user.id, b.reason)
    await db.flush()
    return ScheduleResult(id=rid, version=revision)
