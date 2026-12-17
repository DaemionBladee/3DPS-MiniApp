"""Time reservations and loss handling. All writers acquire configuration_lock first."""

from collections import defaultdict
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.analysis_models import SlicerProfile
from app.database.business_models import AuditLog
from app.database.payment_models import MockHold, OrderEvent, StageOrder
from app.database.production_models import Run
from app.database.scheduling_models import Assignment, CapacityHold, ScheduleEvent, VirtualPrinter
from app.services import alerts, reservations
from app.services.planning import Slot, Task


def event(
    db: AsyncSession,
    order_id: UUID | None,
    kind: str,
    actor: UUID | None,
    reason: str,
    printer: UUID | None = None,
) -> None:
    db.add(
        ScheduleEvent(
            order_id=order_id, kind=kind, actor_id=actor, reason=reason, printer_id=printer
        )
    )


async def current(db: AsyncSession, rid: UUID) -> list[CapacityHold]:
    return list(
        await db.scalars(
            select(CapacityHold)
            .where(CapacityHold.order_id == rid, CapacityHold.status.in_(("held", "confirmed")))
            .order_by(CapacityHold.window_start, CapacityHold.lane_id)
            .with_for_update()
        )
    )


async def check(
    db: AsyncSession, tasks: list[Task], rows: list[CapacityHold], now: datetime, hold: MockHold
) -> bool:
    by_item = {t.item: t for t in tasks}
    total: dict[UUID, int] = defaultdict(int)
    for row in rows:
        task = by_item.get(row.order_item_id)
        printer = await db.get(VirtualPrinter, row.lane_id, with_for_update=True)
        if (
            not task
            or not printer
            or printer.status != "ready"
            or printer.material not in ("both", task.material)
        ):
            return False
        if (
            row.profile_id != task.profile
            or row.printer_model_id != task.model
            or row.window_start <= now
            or row.window_start < printer.window_start
            or row.window_end > printer.window_end
            or row.estimated_seconds != task.seconds * row.quantity
        ):
            return False
        if hold.status == "held":
            if row.status != "held" or row.expires_at != hold.expires_at or row.expires_at <= now:
                return False
        elif hold.status != "firm" or row.status != "confirmed":
            return False
        total[task.item] += row.quantity
    return bool(tasks) and total == {t.item: t.quantity for t in tasks}


async def touch_calendars(db: AsyncSession, rows: list[CapacityHold]) -> None:
    # A maintenance confirmation must cover the same reservations the owner reviewed.
    await db.execute(
        update(VirtualPrinter)
        .where(VirtualPrinter.id.in_({row.lane_id for row in rows}))
        .values(version=VirtualPrinter.version + 1)
    )


async def book(
    db: AsyncSession, order: StageOrder, slots: list[Slot], expiry: datetime, owner: UUID | None
) -> list[CapacityHold]:
    rows = [
        CapacityHold(
            order_id=order.id,
            customer_id=order.customer_id,
            order_item_id=s.task.item,
            printer_model_id=s.task.model,
            profile_id=s.task.profile,
            lane_id=s.printer,
            window_start=s.start,
            window_end=s.end,
            quantity=s.quantity,
            estimated_seconds=s.quantity * s.task.seconds,
            expires_at=min(expiry, s.start),
            status="confirmed" if owner else "held",
        )
        for s in slots
    ]
    await touch_calendars(db, rows)
    db.add_all(rows)
    event(
        db,
        order.id,
        "confirmed" if owner else "held",
        owner or order.customer_id,
        "Reserved compatible printer time",
    )
    await db.flush()
    return rows


async def release(
    db: AsyncSession,
    rid: UUID,
    actor: UUID | None,
    reason: str,
    kind: str = "released",
    *,
    supersede: bool = False,
) -> None:
    rows = await current(db, rid)
    if not rows:
        return
    for assignment in await db.scalars(
        select(Assignment)
        .where(Assignment.order_id == rid, Assignment.status == "approved")
        .with_for_update()
    ):
        assignment.status = "superseded" if supersede else "released"
    await touch_calendars(db, rows)
    for row in rows:
        row.status = kind
    event(db, rid, kind, actor, reason)
    await db.flush()


async def expire(db: AsyncSession, now: datetime) -> None:
    await reservations.expire(db, now)
    ids = await db.scalars(
        select(CapacityHold.order_id)
        .join(MockHold, MockHold.order_id == CapacityHold.order_id)
        .where(
            CapacityHold.status == "held",
            (CapacityHold.expires_at <= now) | (MockHold.expires_at <= now),
        )
        .distinct()
    )
    for rid in ids:
        await release(db, rid, None, "Checkout expired", "expired")


async def invalidate(db: AsyncSession, rid: UUID, now: datetime, actor: UUID | None = None) -> None:
    order = await db.get(StageOrder, rid, with_for_update=True)
    hold = await db.get(MockHold, rid, with_for_update=True)
    assert order and hold
    reason = "Printer time is unavailable. Review the schedule before continuing."
    await release(db, rid, actor, reason, "invalidated")
    if hold.status == "held":
        # No credit yet. Make the customer reserve fresh resources.
        hold.expires_at = min(hold.expires_at, now)
        await reservations.expire(db, now)
        return
    if order.status != "confirmed":
        return
    # Keep paid filament intact. Resume needs a fresh time reservation.
    order.prior_status = order.status
    order.status = "on_hold"
    order.updated_at = now
    order.version += 1
    audit = AuditLog(
        entity_id=rid,
        actor_kind="system",
        system_actor="capacity-clock",
        action="order.hold",
        reason=reason,
        metadata_snapshot={"version": order.version, "stage": "printing", "mode": "simulation"},
    )
    db.add(audit)
    await db.flush()
    alerts.enqueue(db, audit, order.customer_id)
    await alerts.notify(db, rid, order.customer_id, None, "work.hold", order.version)
    db.add(
        OrderEvent(
            order_id=rid,
            version=order.version,
            action="hold",
            status=order.status,
            audit_id=audit.id,
        )
    )
    await db.flush()


async def reconcile(db: AsyncSession, now: datetime) -> None:
    await expire(db, now)
    lost = await db.scalars(
        select(CapacityHold.order_id)
        .join(VirtualPrinter, VirtualPrinter.id == CapacityHold.lane_id)
        .join(SlicerProfile, SlicerProfile.id == CapacityHold.profile_id)
        .outerjoin(
            Assignment, (Assignment.hold_id == CapacityHold.id) & (Assignment.status == "approved")
        )
        .where(
            CapacityHold.status.in_(("held", "confirmed")),
            ~CapacityHold.order_id.in_(select(Run.order_id)),
            (VirtualPrinter.status != "ready")
            | (~SlicerProfile.active)
            | (CapacityHold.window_end <= now)
            | ((CapacityHold.window_start <= now) & (Assignment.id.is_(None))),
        )
        .distinct()
    )
    for rid in lost:
        await invalidate(db, rid, now)
