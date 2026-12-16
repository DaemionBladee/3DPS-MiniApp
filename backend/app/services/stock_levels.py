"""Read-only stock calculations shared by estimates, reservations and the owner desk."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.selectable import ScalarSelect

from app.database.inventory_models import Movement, Reservation, Spool, Variant
from app.intake.catalog import COLORS
from app.pricing.policies import StockFixture


def balances(now: datetime) -> tuple[ScalarSelect[Decimal], ScalarSelect[Decimal]]:
    """Correlate each total separately so many movements never multiply many holds."""
    on_hand = (
        select(func.coalesce(func.sum(Movement.delta_grams), 0))
        .where(Movement.spool_id == Spool.id)
        .correlate(Spool)
        .scalar_subquery()
    )
    reserved = (
        select(func.coalesce(func.sum(Reservation.remaining_grams), 0))
        .where(
            Reservation.spool_id == Spool.id,
            (Reservation.status == "firm")
            | ((Reservation.status == "held") & (Reservation.expires_at > now)),
        )
        .correlate(Spool)
        .scalar_subquery()
    )
    return on_hand, reserved


async def estimate_stock(db: AsyncSession, now: datetime) -> list[StockFixture]:
    # Current approved virtual profiles all require standard 1.75 mm filament.
    # Report a conservative single-brand quantity. Only checkout allocates lots.
    hand, reserved = balances(now)
    lots = (
        select(Variant.material_key, Variant.color_key, func.sum(hand - reserved).label("free"))
        .select_from(Spool)
        .join(Variant)
        .where(
            Spool.mode == "simulation",
            Variant.active,
            Variant.grade == "standard",
            Variant.diameter_mm == Decimal("1.75"),
        )
        .group_by(Variant.id)
        .subquery()
    )
    amounts = {
        (m, c): value
        for m, c, value in await db.execute(
            select(lots.c.material_key, lots.c.color_key, func.max(lots.c.free)).group_by(
                lots.c.material_key, lots.c.color_key
            )
        )
    }
    return [
        StockFixture.model_validate(
            {"material_key": m, "color_key": c, "available_g": amounts.get((m, c), Decimal(0))}
        )
        for m, colors in COLORS.items()
        for c in colors
        if m != "not-sure" and c != "not-sure"
    ]
