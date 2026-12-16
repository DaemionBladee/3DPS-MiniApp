"""Coordinate ledger stock with bounded simulated profile time. Call under configuration_lock."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.payment_models import MockHold, StageOrder
from app.database.pricing_models import PricingEstimate
from app.pricing.policies import AvailabilityDefinition, checksum
from app.pricing.sources import latest_availability
from app.services import reservations
from app.services.order_records import conflict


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
    fixture = await latest_availability(db)
    if (
        not fixture
        or fixture.expires_at <= now
        or checksum(fixture.configuration) != fixture.checksum
    ):
        return False
    hold = await db.get(MockHold, order.id)
    if not reserve and (
        not hold or hold.fixture_id != fixture.id or hold.status != "held" or hold.expires_at <= now
    ):
        return False
    config = AvailabilityDefinition.model_validate(fixture.configuration)
    free = {"capacity:" + c.profile_id: Decimal(c.available_seconds or 0) for c in config.capacity}
    active = await db.scalars(
        select(MockHold).where(
            MockHold.order_id != order.id,
            (MockHold.status == "firm")
            | ((MockHold.status == "held") & (MockHold.expires_at > now)),
        )
    )
    for other in active:
        for key, value in other.demand.items():
            free[key] = free.get(key, Decimal(0)) - Decimal(value)
    needs, items = demand(estimate)
    if any(free.get(key, Decimal(0)) < amount for key, amount in needs.items()):
        return False
    if not reserve or (renew and hold and hold.status == "firm"):
        return bool(
            hold and await reservations.verify_stock(db, order, items, hold, actor, resume=renew)
        )
    expires = min(fixture.expires_at, now + timedelta(minutes=15))
    if not renew:
        if not deadline or min(estimate.expires_at, deadline) <= now:
            return False
        expires = min(expires, estimate.expires_at, deadline)
    if not hold:
        hold = MockHold(order_id=order.id, demand={key: str(value) for key, value in needs.items()})
    elif hold.status == "held" and hold.expires_at > now and not renew:
        raise conflict()
    if not await reservations.allocate(db, order, items, expires, actor):
        return False
    db.add(hold)
    hold.fixture_id = fixture.id
    hold.status = "held"
    hold.expires_at = expires
    await db.flush()
    return True
