"""Inventory writes. Each operation is one reasoned event and zero or more signed entries."""

from decimal import Decimal

from sqlalchemy import func, select, true
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.sql.selectable import Exists

from app.api.inventory_schemas import Adjustment, ReceiveSpool, RecordUse, ReorderPoint, StockResult
from app.core.config import Settings
from app.database.inventory_models import (
    Consumption,
    Movement,
    Reservation,
    Spool,
    StockEvent,
    Supplier,
    Variant,
)
from app.database.models import User
from app.database.payment_models import StageOrder
from app.database.production_models import Run
from app.database.scheduling_models import Assignment, CapacityHold
from app.pricing.configuration import configuration_lock
from app.services.auth import Principal, require_owner
from app.services.order_records import conflict
from app.services.pricing import require_simulation
from app.services.quotations import clock
from app.services.reservations import expire
from app.services.stock_levels import balances
from app.services.transactions import execute_command

type Command = ReceiveSpool | Adjustment | RecordUse | ReorderPoint


async def receive(db: AsyncSession, b: ReceiveSpool) -> Spool:
    if await db.scalar(select(Spool.id).where(Spool.label == b.label.upper())):
        raise conflict("duplicate_label", "This spool label already exists. Use a unique label.")
    variant = await db.scalar(
        select(Variant).where(
            Variant.material_key == b.material_key,
            Variant.color_key == b.color_key,
            func.lower(Variant.brand) == b.brand.lower(),
            Variant.grade == "standard",
            Variant.diameter_mm == Decimal(b.diameter_mm),
        )
    )
    if not variant:
        variant = Variant(
            brand=b.brand,
            grade="standard",
            material_key=b.material_key,
            color_key=b.color_key,
            minimum_g=b.minimum_g,
            diameter_mm=Decimal(b.diameter_mm),
        )
        db.add(variant)
        await db.flush()
    supplier = None
    if b.supplier:
        supplier = await db.scalar(
            select(Supplier).where(func.lower(Supplier.name) == b.supplier.lower())
        )
        if supplier and b.contact and b.contact != supplier.contact:
            raise conflict(
                "supplier_exists",
                "This supplier has different contact details. Leave contact blank to reuse the saved supplier.",
            )
        if not supplier:
            supplier = Supplier(name=b.supplier, contact=b.contact or "")
            db.add(supplier)
            await db.flush()
    spool = Spool(
        variant_id=variant.id,
        label=b.label.upper(),
        location=b.location,
        purchased_grams=b.grams,
        cost_total=Decimal(b.cost_total),
        tare_grams=b.tare_grams,
        supplier_id=supplier.id if supplier else None,
    )
    db.add(spool)
    await db.flush()
    return spool


def scheduled() -> Exists:
    return (
        select(Assignment.id)
        .join(CapacityHold, CapacityHold.id == Assignment.hold_id)
        .where(
            Assignment.order_id == Reservation.order_id,
            CapacityHold.order_item_id == Reservation.order_item_id,
            Assignment.status == "approved",
            ~select(Run.order_id).where(Run.order_id == Assignment.order_id).exists(),
            CapacityHold.status == "confirmed",
            CapacityHold.window_end > func.clock_timestamp(),
        )
        .correlate(Reservation)
        .exists()
    )


async def usage(
    db: AsyncSession, event: StockEvent, b: RecordUse, *, production: bool = False
) -> None:
    reservation = await db.scalar(
        select(Reservation)
        .join(StageOrder)
        .where(
            true() if production else scheduled(),
            Reservation.id == b.reservation_id,
            Reservation.spool_id == b.spool_id,
            Reservation.status == "firm",
            StageOrder.status == "confirmed",
            StageOrder.stage == "printing",
        )
        .with_for_update()
    )
    total = b.grams + b.wasted_grams
    if not reservation or not total or total > reservation.remaining_grams:
        raise conflict(
            "invalid_usage", "Use a confirmed reservation and stay within its remaining grams."
        )
    reservation.remaining_grams -= total
    if not reservation.remaining_grams:
        reservation.status = "consumed"
    event.reservation_id = reservation.id
    event.kind = "consumed" if not reservation.remaining_grams else "partial_use"
    db.add(event)
    event.grams = total
    await db.flush()
    db.add(
        Consumption(
            id=event.id,
            spool_id=b.spool_id,
            reservation_id=reservation.id,
            grams=b.grams,
            wasted_grams=b.wasted_grams,
        )
    )
    await db.flush()
    for kind, weight in (("consume", b.grams), ("waste", b.wasted_grams)):
        if weight:
            db.add(
                Movement(
                    event_id=event.id,
                    consumption_id=event.id,
                    kind=kind,
                    spool_id=b.spool_id,
                    delta_grams=-weight,
                )
            )


async def change(db: AsyncSession, user: User, b: Command) -> StockResult:
    await configuration_lock(db)
    now = await clock(db)
    await expire(db, now)
    spool: Spool | None
    if isinstance(b, ReceiveSpool):
        spool = await receive(db, b)
    else:
        spool = await db.get(Spool, b.spool_id, with_for_update=True)
        if not spool or (not isinstance(b, ReorderPoint) and spool.version != b.version):
            raise conflict(
                "stock_changed", "Stock changed. Refresh the spool and check your figures."
            )
    event = StockEvent(
        actor_id=user.id, variant_id=spool.variant_id, spool_id=spool.id, reason=b.reason
    )
    if isinstance(b, ReorderPoint):
        v = await db.get(Variant, spool.variant_id, with_for_update=True)
        if not v or v.version != b.version:
            raise conflict("variant_changed", "Refresh the stock threshold and try again.")
        v.minimum_g = b.minimum_g
        v.version += 1
        db.add(event)
        event.kind = "minimum"
        event.grams = b.minimum_g
    elif isinstance(b, RecordUse):
        await usage(db, event, b)
        spool.version += 1
    else:
        db.add(event)
        event.kind = b.kind
        event.grams = b.grams
        delta = b.grams
        kind: str = b.kind
        if isinstance(b, Adjustment):
            hand, held = balances(now)
            current, reserved = (
                await db.execute(select(hand, held).select_from(Spool).where(Spool.id == spool.id))
            ).one()
            if b.kind == "count":
                delta -= current
            elif b.kind in ("remove", "waste"):
                delta = -delta
            if current + delta < reserved or (not delta and b.kind != "count"):
                raise conflict(
                    "protected_stock", "Check the quantity. Reserved grams cannot be removed."
                )
            if b.kind in ("count", "add", "remove"):
                kind = "adjustment"
            spool.version += 1
        await db.flush()
        if delta:
            db.add(Movement(spool_id=spool.id, event_id=event.id, kind=kind, delta_grams=delta))
    await db.flush()
    return StockResult(spool_id=spool.id, event_id=event.id)


async def command(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    principal: Principal,
    key: str,
    body: Command,
) -> StockResult:
    require_simulation(settings)

    async def authorize(_db: AsyncSession, user: User) -> None:
        require_owner(user)

    async def apply(db: AsyncSession, user: User) -> StockResult:
        require_owner(user)
        return await change(db, user, body)

    return await execute_command(
        factory,
        settings,
        principal,
        "inventory." + type(body).__name__,
        key,
        body.model_dump(mode="json"),
        StockResult,
        apply,
        authorize,
    )
