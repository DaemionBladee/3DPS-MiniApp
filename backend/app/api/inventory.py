from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.auth import FactoryDependency, PrincipalDependency, SettingsDependency
from app.api.business import BusinessPrincipalDependency, CommandKey, PageLimit, PageOffset
from app.api.inventory_schemas import (
    Adjustment,
    ReceiveSpool,
    RecordUse,
    ReorderPoint,
    SpoolDetail,
    StockPage,
    StockResult,
)
from app.services import inventory, inventory_views
from app.services.auth import require_owner
from app.services.pricing import require_simulation

router = APIRouter(prefix="/api/v1/owner/inventory", tags=["inventory"])


@router.get("")
async def stock(
    principal: PrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
    search: Annotated[str, Query(max_length=80)] = "",
    low: bool = False,
    limit: PageLimit = 20,
    offset: PageOffset = 0,
) -> StockPage:
    require_owner(principal.user)
    require_simulation(settings)
    async with factory() as db:
        return await inventory_views.overview(db, search, low, limit, offset)


@router.get("/spools/{sid}")
async def spool(
    sid: UUID,
    principal: PrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
    limit: PageLimit = 20,
    offset: PageOffset = 0,
    allocation_offset: PageOffset = 0,
) -> SpoolDetail:
    require_owner(principal.user)
    require_simulation(settings)
    async with factory() as db:
        return await inventory_views.detail(db, sid, offset, allocation_offset, limit)


@router.post("/spools", status_code=201)
async def stock_spools(
    body: ReceiveSpool,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
) -> StockResult:
    return await inventory.command(factory, settings, principal, key, body)


@router.post("/adjustments", status_code=201)
async def stock_adjustments(
    body: Adjustment,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
) -> StockResult:
    return await inventory.command(factory, settings, principal, key, body)


@router.post("/usage", status_code=201)
async def stock_usage(
    body: RecordUse,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
) -> StockResult:
    return await inventory.command(factory, settings, principal, key, body)


@router.post("/minimum", status_code=201)
async def stock_minimum(
    body: ReorderPoint,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
) -> StockResult:
    return await inventory.command(factory, settings, principal, key, body)
