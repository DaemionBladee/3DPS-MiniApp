from uuid import UUID

from fastapi import APIRouter

from app.api.auth import FactoryDependency, PrincipalDependency, SettingsDependency
from app.api.business import BusinessPrincipalDependency, CommandKey, PageLimit, PageOffset
from app.api.intake import StorageDependency
from app.api.production_schemas import WorkCommand, WorkDetail, WorkPage, WorkResult
from app.pricing.configuration import configuration_lock
from app.services import production, production_views
from app.services.auth import require_owner
from app.services.pricing import require_simulation

router = APIRouter(prefix="/api/v1/owner/production", tags=["production"])


@router.get("")
async def board(
    principal: PrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
    limit: PageLimit = 20,
    offset: PageOffset = 0,
    closed: bool = False,
) -> WorkPage:
    require_owner(principal.user)
    require_simulation(settings)
    async with factory() as db:
        return await production_views.board(db, principal.user, limit, offset, closed)


@router.get("/{rid}")
async def work(
    rid: UUID,
    principal: PrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
    offset: PageOffset = 0,
) -> WorkDetail:
    require_owner(principal.user)
    require_simulation(settings)
    async with factory() as db:
        await configuration_lock(db)
        return await production_views.detail(db, principal.user, rid, offset)


@router.post("/{rid}")
async def decide(
    rid: UUID,
    body: WorkCommand,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
    storage: StorageDependency,
) -> WorkResult:
    return await production.command(factory, settings, principal, key, rid, body, storage)
