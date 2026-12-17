"""One consistent ledger snapshot for each owner view."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.selectable import CTE

from app.api.inventory_schemas import Allocation, Entry, SpoolDetail, SpoolRow, StockPage
from app.core.errors import AuthError
from app.database.inventory_models import (
    Consumption,
    Material,
    Movement,
    Reservation,
    Spool,
    StockEvent,
    Supplier,
    Variant,
)
from app.database.payment_models import StageOrder
from app.database.production_models import Run
from app.services.inventory import scheduled
from app.services.quotations import clock
from app.services.stock_levels import balances


async def snapshot(db: AsyncSession) -> tuple[datetime, CTE]:
    await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
    now = await clock(db)
    hand, reserved = balances(now)
    rows = (
        select(
            Spool.id,
            Spool.label,
            Spool.version,
            Spool.location,
            Spool.purchased_grams,
            Spool.variant_id,
            Variant.brand,
            Variant.color_key,
            Variant.diameter_mm,
            Variant.minimum_g,
            Variant.version.label("variant_version"),
            Material.type_name.label("material"),
            hand.label("on_hand"),
            reserved.label("reserved"),
        )
        .select_from(Spool)
        .join(Variant)
        .join(Material)
        .cte()
    )
    return now, select(
        rows,
        func.sum(rows.c.on_hand - rows.c.reserved)
        .over(partition_by=rows.c.variant_id)
        .label("variant_free"),
    ).cte()


async def overview(db: AsyncSession, search: str, low: bool, limit: int, offset: int) -> StockPage:
    _, stock = await snapshot(db)
    c = stock.c
    alert = c.variant_free <= c.minimum_g
    query = select(stock)
    if search.strip():
        query = query.where(
            or_(
                *(
                    column.icontains(search.strip(), autoescape=True)
                    for column in (c.label, c.location, c.brand, c.material, c.color_key)
                )
            )
        )
    if low:
        query = query.where(alert)
    count, hand, reserved, alerts = (
        await db.execute(
            select(
                func.count(c.id),
                func.coalesce(func.sum(c.on_hand), 0),
                func.coalesce(func.sum(c.reserved), 0),
                func.count(c.variant_id.distinct()).filter(alert),
            )
        )
    ).one()
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = await db.execute(
        query.order_by(alert.desc(), c.variant_free, c.label).limit(limit).offset(offset)
    )
    return StockPage(
        rows=[SpoolRow.model_validate(r) for r in rows.mappings()],
        total=total or 0,
        low_variants=alerts,
        spool_count=count,
        on_hand=hand,
        reserved=reserved,
    )


async def detail(
    db: AsyncSession, sid: UUID, offset: int, allocation_offset: int, limit: int
) -> SpoolDetail:
    now, stock = await snapshot(db)
    row = (
        (
            await db.execute(
                select(
                    stock,
                    Spool.tare_grams,
                    Spool.purchased_at,
                    Spool.cost_total,
                    Supplier.name.label("supplier"),
                    Supplier.contact,
                )
                .select_from(stock)
                .join(Spool, Spool.id == stock.c.id)
                .outerjoin(Supplier)
                .where(stock.c.id == sid)
            )
        )
        .mappings()
        .first()
    )
    if not row:
        raise AuthError(404, "missing_spool", "Spool not found.")
    allocations = await db.execute(
        select(Reservation, StageOrder.status, scheduled(), Run.order_id)
        .select_from(Reservation)
        .join(StageOrder)
        .outerjoin(Run, Run.order_id == StageOrder.id)
        .where(
            Reservation.spool_id == sid,
            (Reservation.status == "firm")
            | ((Reservation.status == "held") & (Reservation.expires_at > now)),
        )
        .order_by(Reservation.status, Reservation.created_at, Reservation.id)
        .offset(allocation_offset)
        .limit(limit + 1)
    )
    active = [
        Allocation(
            id=r.id,
            order_id=r.order_id,
            order_item_id=r.order_item_id,
            grams=r.grams,
            remaining_grams=r.remaining_grams,
            status=r.status,
            order_status="in_production"
            if run_id
            else "queued"
            if approved and status == "confirmed"
            else status,
            expires_at=r.expires_at,
        )
        for r, status, approved, run_id in allocations
    ]
    delta = (
        select(func.coalesce(func.sum(Movement.delta_grams), 0))
        .where(Movement.event_id == StockEvent.id)
        .scalar_subquery()
    )
    history = await db.execute(
        select(
            StockEvent.id,
            StockEvent.kind,
            StockEvent.reason,
            StockEvent.created_at,
            StockEvent.grams,
            delta.label("delta"),
            func.coalesce(Consumption.wasted_grams, 0).label("waste"),
            Reservation.order_id,
            Reservation.order_item_id,
        )
        .select_from(StockEvent)
        .outerjoin(Reservation, StockEvent.reservation_id == Reservation.id)
        .outerjoin(Consumption, Consumption.id == StockEvent.id)
        .where(
            StockEvent.variant_id == row["variant_id"],
            (StockEvent.spool_id == sid) | (StockEvent.kind == "minimum"),
        )
        .order_by(StockEvent.created_at.desc(), StockEvent.id)
        .offset(offset)
        .limit(limit + 1)
    )
    events = [Entry.model_validate(r) for r in history.mappings()]
    return SpoolDetail(
        **row,
        reservations=active[:limit],
        more_reservations=len(active) > limit,
        events=events[:limit],
        more_events=len(events) > limit,
    )
