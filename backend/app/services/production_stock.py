"""Reconcile previous usage and new measured grams once per attempt."""

from collections.abc import Sequence
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.inventory_schemas import RecordUse
from app.api.production_schemas import Output
from app.database.inventory_models import Consumption, Reservation, Spool, StockEvent
from app.database.production_models import Job, JobUsage
from app.services import inventory, reservations
from app.services.order_records import conflict


async def stock(db: AsyncSession, order: UUID, item: UUID) -> Sequence[tuple[Reservation, Spool]]:
    result = await db.execute(
        select(Reservation, Spool)
        .join(Spool)
        .where(
            Reservation.order_id == order,
            Reservation.order_item_id == item,
            Reservation.status == "firm",
        )
        .order_by(Spool.purchased_at, Spool.id, Reservation.id)
        .with_for_update()
    )
    return [(r, s) for r, s in result]


def material_cost(spool: Spool, weight: Decimal) -> Decimal:
    return (weight * spool.cost_total / spool.purchased_grams).quantize(Decimal(".001"))


def link(db: AsyncSession, job: Job, identity: UUID, spool: Spool, weight: Decimal) -> None:
    cost = material_cost(spool, weight)
    db.add(JobUsage(job_id=job.id, consumption_id=identity, cost_mmk=cost))


async def unlinked(
    db: AsyncSession, order: UUID, item: UUID
) -> Sequence[tuple[Consumption, Spool]]:
    result = await db.execute(
        select(Consumption, Spool)
        .join(Reservation, Consumption.reservation_id == Reservation.id)
        .join(Spool, Consumption.spool_id == Spool.id)
        .outerjoin(JobUsage, JobUsage.consumption_id == Consumption.id)
        .where(
            Reservation.order_id == order,
            Reservation.order_item_id == item,
            JobUsage.job_id.is_(None),
        )
    )
    return [(r, s) for r, s in result]


async def record(db: AsyncSession, job: Job, owner: UUID, b: Output) -> None:
    part, waste = b.grams, b.wasted_grams
    if (
        b.completed
        and not part
        and not await db.scalar(
            select(Consumption.id)
            .join(JobUsage, JobUsage.consumption_id == Consumption.id)
            .where(JobUsage.job_id == job.id, Consumption.grams > 0)
            .limit(1)
        )
    ):
        raise conflict("missing_usage", "Record part weight for the completed units.")
    if job.status == "queued" and part + waste:
        raise conflict("not_started", "An unstarted job cannot consume stock.")
    rows = await stock(db, job.order_id, job.item_id)
    if part + waste > sum(r.remaining_grams for r, _ in rows):
        raise conflict("overdraw", "Usage exceeds the remaining reservation for this item.")
    for r, spool in rows:
        if not part + waste:
            break
        used = min(part, r.remaining_grams)
        scrap = min(waste, r.remaining_grams - used)
        use = RecordUse.model_validate(
            dict(
                spool_id=spool.id,
                version=spool.version,
                reason=b.reason,
                reservation_id=r.id,
                grams=str(used),
                wasted_grams=str(scrap),
            )
        )
        event = StockEvent(
            actor_id=owner, variant_id=spool.variant_id, spool_id=spool.id, reason=b.reason
        )
        await inventory.usage(db, event, use, production=True)
        spool.version += 1
        link(db, job, event.id, spool, used + scrap)
        part -= used
        waste -= scrap
    await db.flush()
    other = await db.scalar(
        select(Job.id)
        .where(
            Job.item_id == job.item_id,
            Job.id != job.id,
            Job.status.in_(("queued", "running", "paused")),
        )
        .limit(1)
    )
    if not other:
        for reservation, _ in rows:
            if reservation.status == "firm":
                reservations.transition(
                    db, reservation, "released", owner, "Attempt closed, release unused filament"
                )
