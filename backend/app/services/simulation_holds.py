"""Bounded M09 stock and profile-time reservations. Call under configuration_lock."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.payment_models import MockHold, StageOrder
from app.database.pricing_models import PricingEstimate
from app.pricing.policies import AvailabilityDefinition, checksum
from app.pricing.sources import latest_availability
from app.services.order_records import conflict


def demand(estimate: PricingEstimate) -> dict[str, Decimal]:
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
            needs[f"stock:{spec['material_key']}:{spec['color_key']}"] += (
                Decimal(metrics["filament_g"]) * allowance * spec["quantity"]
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
    return needs


async def available(
    db: AsyncSession,
    order: StageOrder,
    estimate: PricingEstimate,
    now: datetime,
    *,
    reserve: bool = False,
    renew: bool = False,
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
    free = {
        f"stock:{s.material_key}:{s.color_key}": s.available_g or Decimal(0) for s in config.stock
    }
    free.update(
        {"capacity:" + c.profile_id: Decimal(c.available_seconds or 0) for c in config.capacity}
    )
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
    needs = demand(estimate)
    if any(free.get(key, Decimal(0)) < amount for key, amount in needs.items()):
        return False
    if reserve:
        expires = min(fixture.expires_at, now + timedelta(minutes=15))
        if not renew:
            if not deadline or min(estimate.expires_at, deadline) <= now:
                return False
            expires = min(expires, estimate.expires_at, deadline)
        if not hold:
            hold = MockHold(
                order_id=order.id, demand={key: str(value) for key, value in needs.items()}
            )
            db.add(hold)
        elif hold.status == "held" and hold.expires_at > now and not renew:
            raise conflict()
        hold.fixture_id = fixture.id
        hold.status = "held"
        hold.expires_at = expires
        await db.flush()
    return True
