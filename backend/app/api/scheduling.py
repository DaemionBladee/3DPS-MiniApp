from uuid import UUID

from fastapi import APIRouter
from pydantic import AwareDatetime

from app.api.auth import FactoryDependency, PrincipalDependency, SettingsDependency
from app.api.business import BusinessPrincipalDependency, CommandKey, PageLimit, PageOffset
from app.api.scheduling_schemas import (
    ApprovePlan,
    ChangePrinter,
    Fleet,
    HoldPage,
    JobPlan,
    NewPrinter,
    QueuePage,
    ScheduleResult,
)
from app.pricing.configuration import configuration_lock
from app.services import assignments, scheduling
from app.services.auth import require_owner
from app.services.pricing import require_simulation

router = APIRouter(prefix="/api/v1/owner", tags=["scheduling"])


@router.get("/printers")
async def printers(
    principal: PrincipalDependency, factory: FactoryDependency, settings: SettingsDependency
) -> Fleet:
    require_owner(principal.user)
    require_simulation(settings)
    async with factory() as db:
        return await scheduling.fleet(db)


@router.post("/printers", status_code=201)
async def add_printer(
    body: NewPrinter,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
) -> ScheduleResult:
    return await scheduling.command(factory, settings, principal, key, body)


@router.post("/printers/shifts")
async def shifts(
    body: ChangePrinter,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
) -> ScheduleResult:
    return await scheduling.command(factory, settings, principal, key, body)


@router.get("/capacity-holds")
async def holds(
    principal: PrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
    limit: PageLimit = 20,
    offset: PageOffset = 0,
) -> HoldPage:
    require_owner(principal.user)
    require_simulation(settings)
    async with factory() as db:
        return await assignments.holds(db, limit, offset)


@router.get("/jobs")
async def jobs(
    principal: PrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
    limit: PageLimit = 20,
    offset: PageOffset = 0,
) -> QueuePage:
    require_owner(principal.user)
    require_simulation(settings)
    async with factory() as db:
        return await assignments.queue(db, principal.user, limit, offset)


@router.get("/jobs/{rid}")
async def job(
    rid: UUID,
    principal: PrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
    printer_id: UUID | None = None,
    start_at: AwareDatetime | None = None,
    offset: PageOffset = 0,
) -> JobPlan:
    require_owner(principal.user)
    require_simulation(settings)
    async with factory() as db:
        await configuration_lock(db)
        return (await assignments.propose(db, principal.user, rid, printer_id, start_at, offset))[0]


@router.post("/jobs/{rid}/assignments", status_code=201)
async def assign(
    rid: UUID,
    body: ApprovePlan,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
) -> ScheduleResult:
    return await scheduling.command(factory, settings, principal, key, body, rid)
