from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.auth import FactoryDependency, PrincipalDependency, SettingsDependency
from app.api.business import BusinessPrincipalDependency, CommandKey, PageLimit, PageOffset
from app.api.quotation_schemas import (
    CustomerCommand,
    CustomerReview,
    OwnerCommand,
    OwnerReview,
    Queue,
    Receipt,
    State,
)
from app.services.quotation_views import detail, queue
from app.services.quotations import command

router = APIRouter(prefix="/api/v1", tags=["simulation-quotations"])


@router.get("/quotations")
async def customer_queue(
    principal: PrincipalDependency,
    factory: FactoryDependency,
    search: Annotated[str, Query(max_length=80)] = "",
    stage: Literal["printing", "design", ""] = "",
    status: State | Literal["", "soon"] = "",
    sort: Literal["priority", "recent", "expiry"] = "priority",
    limit: PageLimit = 20,
    offset: PageOffset = 0,
) -> Queue:
    async with factory() as db:
        return await queue(db, principal.user, False, search, stage, status, sort, limit, offset)


@router.get("/quotations/{request_id}", response_model=CustomerReview)
async def customer_review(
    request_id: UUID, principal: PrincipalDependency, factory: FactoryDependency
) -> CustomerReview | OwnerReview:
    async with factory() as db:
        return await detail(db, principal.user, False, request_id)


@router.post("/quotations/{request_id}")
async def customer_decision(
    request_id: UUID,
    body: CustomerCommand,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
) -> Receipt:
    return await command(factory, settings, principal, key, request_id, body, owner=False)


@router.get("/owner/quotations")
async def owner_queue(
    principal: PrincipalDependency,
    factory: FactoryDependency,
    search: Annotated[str, Query(max_length=80)] = "",
    stage: Literal["printing", "design", ""] = "",
    status: State | Literal["", "soon"] = "",
    sort: Literal["priority", "recent", "expiry"] = "priority",
    limit: PageLimit = 20,
    offset: PageOffset = 0,
) -> Queue:
    async with factory() as db:
        return await queue(db, principal.user, True, search, stage, status, sort, limit, offset)


@router.get("/owner/quotations/{request_id}", response_model=OwnerReview)
async def owner_review(
    request_id: UUID, principal: PrincipalDependency, factory: FactoryDependency
) -> CustomerReview | OwnerReview:
    async with factory() as db:
        return await detail(db, principal.user, True, request_id)


@router.post("/owner/quotations/{request_id}")
async def owner_decision(
    request_id: UUID,
    body: OwnerCommand,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
) -> Receipt:
    return await command(factory, settings, principal, key, request_id, body, owner=True)
