"""Owner decisions. Serialize calendar changes with checkout and inventory."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.registry import safe_profile
from app.api.scheduling_schemas import (
    ApprovePlan,
    ChangePrinter,
    Fleet,
    ModelInfo,
    NewPrinter,
    PhysicalInfo,
    PrinterInfo,
    ScheduleResult,
)
from app.core.config import Settings
from app.database.analysis_models import SlicerProfile, VirtualPrinterModel
from app.database.models import User
from app.database.production_models import Run
from app.database.scheduling_models import CapacityHold, PhysicalPrinter, VirtualPrinter
from app.pricing.configuration import configuration_lock
from app.services import capacity
from app.services.auth import Principal, require_owner
from app.services.order_records import conflict
from app.services.pricing import require_simulation
from app.services.quotations import clock
from app.services.transactions import execute_command


async def models(db: AsyncSession) -> list[ModelInfo]:
    result: dict[UUID, ModelInfo] = {}
    rows = await db.execute(
        select(VirtualPrinterModel, SlicerProfile)
        .join(SlicerProfile)
        .where(SlicerProfile.active)
        .order_by(VirtualPrinterModel.version.desc(), SlicerProfile.key)
    )
    for model, profile in rows:
        try:
            safe_profile(profile)
        except ValueError:
            continue
        caps = model.capabilities
        if model.id not in result:
            result[model.id] = ModelInfo(
                id=model.id,
                name=f"{model.key} · v{model.version}",
                build=caps["build_mm"],
                materials=[],
                nozzle=caps["nozzle_mm"],
            )
        if profile.material_key not in result[model.id].materials:
            result[model.id].materials.append(profile.material_key)
    return list(result.values())[:50]


async def fleet(db: AsyncSession) -> Fleet:
    now = await clock(db)
    loads = (
        select(
            CapacityHold.lane_id,
            func.sum(CapacityHold.estimated_seconds).label("seconds"),
            func.count(CapacityHold.order_id.distinct()).label("orders"),
        )
        .where(
            (CapacityHold.status == "confirmed")
            | ((CapacityHold.status == "held") & (CapacityHold.expires_at > now))
        )
        .group_by(CapacityHold.lane_id)
        .subquery()
    )
    rows = await db.execute(
        select(VirtualPrinter, loads.c.seconds, loads.c.orders)
        .outerjoin(loads, loads.c.lane_id == VirtualPrinter.id)
        .order_by(VirtualPrinter.display_name)
        .limit(50)
    )
    printers = [
        PrinterInfo(
            id=p.id,
            model_id=p.printer_model_id,
            name=p.display_name,
            material=p.material,
            status=p.status,
            version=p.version,
            start=p.window_start,
            end=p.window_end,
            reserved_seconds=seconds or 0,
            affected_orders=orders or 0,
        )
        for p, seconds, orders in rows
    ]
    physical = await db.scalars(
        select(PhysicalPrinter).order_by(PhysicalPrinter.display_name).limit(50)
    )
    return Fleet(
        models=await models(db),
        printers=printers,
        server_time=now,
        physical=[
            PhysicalInfo(name=p.display_name, status=p.status, calibrated=p.calibrated)
            for p in physical
        ],
    )


def validate_shift(start: datetime, end: datetime, now: datetime) -> None:
    if not now < end <= now + timedelta(days=30) or not timedelta(0) < end - start <= timedelta(
        days=7
    ):
        raise conflict(
            "bad_window", "Choose a shift up to seven days long ending within the next 30 days."
        )


async def change(db: AsyncSession, user: User, b: NewPrinter | ChangePrinter) -> ScheduleResult:
    now = await clock(db)
    if isinstance(b, NewPrinter):
        await capacity.reconcile(db, now)
        validate_shift(b.window_start, b.window_end, now)
        supported = next((m.materials for m in await models(db) if m.id == b.model_id), [])
        requested = {"dev-pla", "dev-petg"} if b.material == "both" else {b.material}
        if not requested.issubset(supported):
            raise conflict("model_changed", "Check active slicing profiles.")
        if (await db.scalar(select(func.count()).select_from(VirtualPrinter)) or 0) >= 50:
            raise conflict("fleet_limit", "The virtual workshop supports up to 50 printers.")
        if await db.scalar(
            select(VirtualPrinter.id).where(
                func.lower(VirtualPrinter.display_name) == b.display_name.lower()
            )
        ):
            raise conflict("duplicate_printer", "Give the virtual printer a unique name.")
        printer = VirtualPrinter(
            printer_model_id=b.model_id,
            display_name=b.display_name,
            material=b.material,
            status="ready",
            window_start=b.window_start,
            window_end=b.window_end,
        )
        db.add(printer)
        await db.flush()
    else:
        existing = await db.get(VirtualPrinter, b.printer_id, with_for_update=True)
        if not existing or existing.version != b.version:
            raise conflict("calendar_changed", "Refresh the printer calendar.")
        await capacity.reconcile(db, now)
        printer = existing
        affected = (
            await db.scalars(
                select(CapacityHold.order_id)
                .where(
                    CapacityHold.lane_id == printer.id,
                    CapacityHold.status.in_(("held", "confirmed")),
                )
                .distinct()
            )
        ).all()
        if b.status == "maintenance":
            for rid in affected:
                if await db.get(Run, rid):
                    raise conflict(
                        "active_work", "Finish or cancel production attempts before maintenance."
                    )
                await capacity.invalidate(db, rid, now, user.id)
        else:
            assert b.window_start and b.window_end
            validate_shift(b.window_start, b.window_end, now)
            if affected:
                raise conflict(
                    "busy_calendar", "Release current reservations before replacing the shift."
                )
            printer.window_start = b.window_start
            printer.window_end = b.window_end
        printer.status = b.status
        printer.version += 1
    capacity.event(db, None, printer.status, user.id, b.reason, printer.id)
    return ScheduleResult(id=printer.id, version=printer.version)


async def command(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    principal: Principal,
    key: str,
    body: NewPrinter | ChangePrinter | ApprovePlan,
    order_id: UUID | None = None,
) -> ScheduleResult:
    require_simulation(settings)

    async def authorize(_db: AsyncSession, user: User) -> None:
        require_owner(user)

    async def apply(db: AsyncSession, user: User) -> ScheduleResult:
        require_owner(user)
        await configuration_lock(db)
        if isinstance(body, ApprovePlan):
            from app.services.assignments import approve

            assert order_id
            return await approve(db, user, order_id, body)
        return await change(db, user, body)

    try:
        return await execute_command(
            factory,
            settings,
            principal,
            "schedule." + type(body).__name__,
            key,
            {"order": str(order_id), "body": body.model_dump(mode="json")},
            ScheduleResult,
            apply,
            authorize,
        )
    except IntegrityError as error:
        if getattr(error.orig, "sqlstate", None) in {"23P01", "23514", "23505"}:
            raise conflict(
                "calendar_changed", "This slot changed. Refresh the schedule."
            ) from error
        raise
