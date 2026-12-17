"""Filament allocation. Writers hold configuration_lock in the order transaction."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.inventory_models import Reservation, Spool, StockEvent, Variant
from app.database.payment_models import MockHold, StageOrder
from app.services.alerts import notify
from app.services.quotations import clock
from app.services.stock_levels import balances


@dataclass(frozen=True)
class Need:
    item: UUID
    material: str
    color: str
    diameter: Decimal
    grams: Decimal

    def matches(self, variant: Variant) -> bool:
        return (
            variant.active
            and variant.grade == "standard"
            and (variant.material_key, variant.color_key, variant.diameter_mm)
            == (self.material, self.color, self.diameter)
        )


def transition(
    db: AsyncSession, r: Reservation, status: str, actor: UUID | None, reason: str
) -> None:
    db.add(
        StockEvent(
            kind=status,
            actor_id=actor,
            spool_id=r.spool_id,
            variant_id=r.variant_id,
            reservation_id=r.id,
            grams=r.remaining_grams,
            reason=reason,
        )
    )
    r.status = status
    if status in {"expired", "released"}:
        r.remaining_grams = Decimal(0)


async def expire(db: AsyncSession, now: datetime) -> None:
    rows = await db.scalars(
        select(Reservation)
        .join(MockHold, MockHold.order_id == Reservation.order_id)
        .where(
            Reservation.status == "held",
            (Reservation.expires_at <= now) | (MockHold.expires_at <= now),
        )
        .with_for_update(of=Reservation)
    )
    for r in rows:
        transition(db, r, "expired", None, "Checkout window ended")
    await db.flush()


async def release_stock(db: AsyncSession, order_id: UUID, actor: UUID, reason: str) -> None:
    for r in await db.scalars(
        select(Reservation)
        .where(Reservation.order_id == order_id, Reservation.status.in_(("held", "firm")))
        .with_for_update()
    ):
        transition(db, r, "released", actor, reason)


async def allocate(
    db: AsyncSession, order: StageOrder, items: list[Need], expires: datetime, actor: UUID | None
) -> bool:
    # Lock compatible spools in a stable order. Then take a fresh ledger snapshot.
    compatible = (
        Spool.mode == order.mode,
        Variant.active,
        Variant.grade == "standard",
        tuple_(Variant.material_key, Variant.color_key, Variant.diameter_mm).in_(
            {(i.material, i.color, i.diameter) for i in items}
        ),
    )
    # Keep the bind count proportional to the number of item specifications,
    # even when the ledger contains years of historical spool receipts.
    await db.execute(
        select(Spool.id)
        .join(Variant)
        .where(*compatible)
        .order_by(Spool.id)
        .with_for_update(of=Spool)
    )
    now = await clock(db)
    if expires <= now:
        return False
    await expire(db, now)
    hand, reserved = balances(now)
    stock = await db.execute(
        select(Spool, Variant, hand - reserved)
        .join(Variant)
        .where(*compatible, hand > reserved)
        .order_by(Spool.purchased_at, Spool.id)
    )
    free: dict[UUID, Decimal] = {}
    lots: dict[Variant, list[Spool]] = defaultdict(list)
    for spool, variant, grams in stock:
        if grams > 0:
            lots[variant].append(spool)
            free[spool.id] = grams
    # Build the entire plan before posting any events, including paid retries.
    above_minimum = {
        v for v, spools in lots.items() if sum(free[s.id] for s in spools) > v.minimum_g
    }
    plan: list[Reservation] = []
    for need in sorted(items, key=lambda n: n.grams, reverse=True):
        left = need.grams
        for v, spools in lots.items():
            if not need.matches(v) or sum(free[s.id] for s in spools) < left:
                continue
            for s in spools:
                amount = min(free[s.id], left)
                if amount > 0:
                    plan.append(
                        Reservation(
                            order_id=order.id,
                            order_item_id=need.item,
                            customer_id=order.customer_id,
                            spool_id=s.id,
                            variant_id=v.id,
                            grams=amount,
                            remaining_grams=amount,
                            status="firm" if actor else "held",
                            expires_at=expires,
                        )
                    )
                    free[s.id] -= amount
                    left -= amount
                if not left:
                    break
            break
        if left:
            return False
    # One alert per transaction, only when a reservation crosses the reorder point.
    if any(sum(free[s.id] for s in lots[v]) <= v.minimum_g for v in above_minimum):
        await notify(
            db,
            order.id,
            order.customer_id,
            actor or order.customer_id,
            "work.low_stock",
            order.version,
        )
    db.add_all(plan)
    await db.flush()
    for r in plan:
        transition(
            db,
            r,
            r.status,
            actor or order.customer_id,
            "Paid order resumed" if actor else "Printing checkout",
        )
    return True


async def verify_stock(
    db: AsyncSession,
    order: StageOrder,
    items: list[Need],
    hold: MockHold,
    actor: UUID | None,
    *,
    resume: bool,
) -> bool:
    # A paid pause preserves firm allocations and any recorded partial usage.
    rows = (
        await db.execute(
            select(Reservation, Variant)
            .join(Variant, Variant.id == Reservation.variant_id)
            .join(Spool, Spool.id == Reservation.spool_id)
            .where(
                Reservation.order_id == order.id,
                Reservation.status.in_(("held", "firm", "consumed")),
            )
            .order_by(Spool.id)
            .with_for_update(of=(Spool, Reservation))
        )
    ).all()
    now = await clock(db)
    if not resume and hold.expires_at <= now:
        return False
    needs = {n.item: n for n in items}
    total: dict[UUID, Decimal] = defaultdict(Decimal)
    for r, v in rows:
        n = needs.get(r.order_item_id)
        if not n or not n.matches(v):
            return False
        if resume:
            if r.status not in {"firm", "consumed"}:
                return False
        elif r.status != "held" or r.expires_at != hold.expires_at:
            return False
        total[n.item] += r.grams
    if total != {i.item: i.grams for i in items}:
        return False
    if actor and not resume:
        for r, _ in rows:
            transition(db, r, "firm", actor, "Transfer verified")
    return True
