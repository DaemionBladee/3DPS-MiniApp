"""Coordinate stock with schedule-backed capacity. Call under configuration_lock."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.payment_models import MockHold, StageOrder
from app.database.pricing_models import PricingEstimate
from app.services import capacity, planning, reservations
from app.services.order_records import conflict
from app.services.quotations import clock


def demand(estimate: PricingEstimate) -> tuple[dict[str, Decimal], list[reservations.Need]]:
    items = []
    needs: dict[str, Decimal] = defaultdict(Decimal)
    policy = estimate.policy_snapshot
    try:
        allowance = (
            1 + Decimal(policy["waste_fraction"]) + Decimal(policy["support_overhead_fraction"])
        )
        for item in estimate.source_snapshot["items"]:
            spec = item["specification"]
            metrics = item["metrics"]
            if not item["authoritative"] or not metrics:
                raise ValueError
            grams = (Decimal(metrics["filament_g"]) * allowance * spec["quantity"]).quantize(
                Decimal("0.001"), rounding=ROUND_CEILING
            )
            if grams <= 0 or metrics["print_seconds"] <= 0:
                raise ValueError
            items.append(
                reservations.Need(
                    UUID(item["item_id"]),
                    spec["material_key"],
                    spec["color_key"],
                    Decimal(str(item["profile"]["configuration"]["filament_mm"])),
                    grams,
                )
            )
            needs["capacity:" + item["profile"]["id"]] += (
                Decimal(metrics["print_seconds"]) * spec["quantity"]
            )
        if not needs or min(needs.values()) <= 0:
            raise ValueError
    except (TypeError, ValueError, KeyError, ArithmeticError) as error:
        raise conflict(
            "missing_demand", "Complete slicing and material estimates are required."
        ) from error
    return needs, items


async def available(
    db: AsyncSession,
    order: StageOrder,
    estimate: PricingEstimate,
    now: datetime,
    *,
    reserve: bool = False,
    renew: bool = False,
    actor: UUID | None = None,
    deadline: datetime | None = None,
) -> bool:
    if order.stage != "printing" or order.mode != "simulation":
        return False
    tasks = await planning.requirements(db, estimate.source_snapshot)
    if not tasks:
        return False
    needs, items = demand(estimate)
    hold = await db.get(MockHold, order.id, with_for_update=True)
    now = await clock(db)
    if not reserve:
        if not hold or hold.status != "held" or hold.expires_at <= now:
            return False
        rows = await capacity.current(db, order.id)
        if not await capacity.check(db, tasks, rows, now, hold):
            return False
        if not await reservations.verify_stock(db, order, items, hold, actor, resume=False):
            return False
        if actor:
            await capacity.touch_calendars(db, rows)
            for row in rows:
                row.status = "confirmed"
            capacity.event(db, order.id, "confirmed", actor, "Transfer verified")
        return True

    await capacity.expire(db, now)
    expires = now + timedelta(minutes=15)
    if not renew:
        if not deadline or min(estimate.expires_at, deadline) <= now:
            return False
        expires = min(expires, estimate.expires_at, deadline)
        if hold and hold.status == "held" and hold.expires_at > now:
            raise conflict()
    elif not actor:
        return False
    firm = bool(hold and hold.status == "firm")
    if firm:
        if (
            not renew
            or not hold
            or not await reservations.verify_stock(db, order, items, hold, actor, resume=True)
        ):
            return False
        saved = await capacity.current(db, order.id)
        if await capacity.check(db, tasks, saved, now, hold):
            return True
        await capacity.release(db, order.id, actor, "Recheck paid order")
    slots = planning.plan(tasks, await planning.gaps(db, now, expires))
    if not slots:
        return False
    if not firm and not await reservations.allocate(db, order, items, expires, actor):
        return False
    if not hold:
        hold = MockHold(order_id=order.id, demand={k: str(v) for k, v in needs.items()})
        db.add(hold)
    # The M09 summary still drives the payment journal and expiry display.
    # Only the per-item calendar and spool reservations can authorize settlement.
    hold.status = "firm" if renew else "held"
    hold.expires_at = expires
    await capacity.book(db, order, slots, expires, actor)
    return True
