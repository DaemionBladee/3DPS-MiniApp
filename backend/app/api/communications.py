from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import FactoryDependency, PrincipalDependency, SettingsDependency
from app.api.business import BusinessPrincipalDependency, CommandKey, PageOffset
from app.api.communication_schemas import (
    CommunicationResult,
    Conversation,
    Failures,
    Inbox,
    Reply,
    Subscription,
    Summary,
    Topics,
)
from app.api.order_schemas import Version
from app.database.models import User
from app.services import inbox, reports, support
from app.services.auth import require_owner
from app.services.transactions import execute_command

router = APIRouter(prefix="/api/v1", tags=["communications"])


@router.get("/notifications")
async def notifications(
    principal: PrincipalDependency,
    factory: FactoryDependency,
    offset: PageOffset = 0,
    unread: bool = False,
) -> Inbox:
    async with factory() as db:
        return await inbox.inbox(db, principal.user, offset, unread)


@router.post("/notifications/preferences")
async def preferences(
    body: Subscription,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
    key: CommandKey,
) -> CommunicationResult:
    async def save(db: AsyncSession, user: User) -> CommunicationResult:
        return await inbox.subscribe(db, user, body)

    return await execute_command(
        factory,
        settings,
        principal,
        "preferences." + principal.user.role,
        key,
        body.model_dump(),
        CommunicationResult,
        save,
    )


@router.post("/notifications/{identity}/read")
async def acknowledge(
    identity: UUID,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
    key: CommandKey,
) -> CommunicationResult:
    async def save(db: AsyncSession, user: User) -> CommunicationResult:
        return await inbox.mark_read(db, user, identity)

    return await execute_command(
        factory,
        settings,
        principal,
        f"read.{principal.user.role}.{identity}",
        key,
        {},
        CommunicationResult,
        save,
    )


@router.get("/owner/notifications/failures")
async def failures(
    principal: PrincipalDependency, factory: FactoryDependency, offset: PageOffset = 0
) -> Failures:
    async with factory() as db:
        return await inbox.failures(db, principal.user, offset)


@router.post("/owner/notifications/{identity}/retry")
async def redeliver(
    identity: UUID,
    body: Version,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
    key: CommandKey,
) -> CommunicationResult:
    require_owner(principal.user)

    async def save(db: AsyncSession, user: User) -> CommunicationResult:
        return await inbox.retry(db, user, identity, body.version)

    return await execute_command(
        factory,
        settings,
        principal,
        "retry." + str(identity),
        key,
        body.model_dump(),
        CommunicationResult,
        save,
    )


@router.get("/support")
async def support_list(
    principal: PrincipalDependency,
    factory: FactoryDependency,
    view: support.Filter = "open",
    offset: PageOffset = 0,
) -> Topics:
    async with factory() as db:
        return await support.topics(db, principal.user, view, offset)


@router.get("/support/{rid}")
async def conversation(
    rid: UUID,
    principal: PrincipalDependency,
    factory: FactoryDependency,
    before: Annotated[int | None, Query(ge=1, le=2147483647)] = None,
) -> Conversation:
    async with factory() as db:
        return await support.conversation(db, principal.user, rid, before)


@router.post("/support/{rid}")
async def respond(
    rid: UUID,
    body: Reply,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
    key: CommandKey,
) -> CommunicationResult:
    async def save(db: AsyncSession, user: User) -> CommunicationResult:
        return await support.reply(db, user, rid, body)

    return await execute_command(
        factory,
        settings,
        principal,
        f"support.{principal.user.role}.{rid}",
        key,
        body.model_dump(),
        CommunicationResult,
        save,
    )


@router.get("/owner/reports/summary")
async def summary(
    principal: PrincipalDependency,
    factory: FactoryDependency,
    mode: reports.Mode = "live",
    days: Annotated[int, Query(ge=0, le=366)] = 30,
) -> Summary:
    async with factory() as db:
        return await reports.summary(db, principal.user, mode, days)
