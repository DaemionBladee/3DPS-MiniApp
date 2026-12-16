from uuid import UUID

from fastapi import APIRouter, Response

from app.api.auth import FactoryDependency, PrincipalDependency, SettingsDependency
from app.api.business import BusinessPrincipalDependency, CommandKey, PageLimit, PageOffset
from app.api.order_schemas import (
    AccountDetails,
    CustomerAction,
    OrderDetail,
    Orders,
    OwnerAction,
    Result,
    Status,
    Version,
)
from app.core.errors import AuthError
from app.services import bank_accounts, order_views, orders
from app.services.auth import require_owner

router = APIRouter(prefix="/api/v1", tags=["simulation-orders"])


@router.get("/owner/orders")
async def owner_orders(
    principal: PrincipalDependency,
    factory: FactoryDependency,
    status: Status | None = None,
    limit: PageLimit = 20,
    offset: PageOffset = 0,
) -> Orders:
    async with factory() as db:
        return await order_views.queue(db, principal.user, True, status, limit, offset)


@router.get("/orders")
async def customer_orders(
    principal: PrincipalDependency,
    factory: FactoryDependency,
    status: Status | None = None,
    limit: PageLimit = 20,
    offset: PageOffset = 0,
) -> Orders:
    async with factory() as db:
        return await order_views.queue(db, principal.user, False, status, limit, offset)


@router.get("/owner/orders/{rid}")
async def owner_order(
    rid: UUID, principal: PrincipalDependency, factory: FactoryDependency
) -> OrderDetail:
    async with factory() as db:
        return await order_views.detail(db, principal.user, True, rid)


@router.get("/orders/{rid}")
async def customer_order(
    rid: UUID, principal: PrincipalDependency, factory: FactoryDependency
) -> OrderDetail:
    async with factory() as db:
        return await order_views.detail(db, principal.user, False, rid)


async def receipt_response(
    rid: UUID,
    principal: PrincipalDependency,
    factory: FactoryDependency,
    *,
    owner: bool,
    version: int | None,
) -> Response:
    async with factory() as db:
        data = await order_views.receipt(db, principal.user, rid, owner=owner, version=version)
    if not data:
        raise AuthError(404, "receipt_missing", "No receipt available.")
    return Response(
        content=data,
        media_type="image/jpeg",
        headers={
            "Content-Disposition": 'inline; filename="transfer-proof.jpg"',
            "Cross-Origin-Resource-Policy": "same-origin",
        },
    )


@router.get("/orders/{rid}/receipt", response_class=Response)
async def customer_receipt(
    rid: UUID,
    principal: PrincipalDependency,
    factory: FactoryDependency,
    version: int | None = None,
) -> Response:
    return await receipt_response(rid, principal, factory, owner=False, version=version)


@router.get("/owner/orders/{rid}/receipt", response_class=Response)
async def evidence(
    rid: UUID,
    principal: PrincipalDependency,
    factory: FactoryDependency,
    version: int | None = None,
) -> Response:
    return await receipt_response(rid, principal, factory, owner=True, version=version)


@router.post("/orders/{rid}/checkout")
async def checkout(
    rid: UUID,
    body: CustomerAction,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
) -> Result:
    return await orders.command(factory, settings, principal, key, rid, body, owner=False)


@router.post("/owner/orders/{rid}/verification")
async def verification(
    rid: UUID,
    body: OwnerAction,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
) -> Result:
    return await orders.command(factory, settings, principal, key, rid, body, owner=True)


@router.get("/owner/payment-account")
async def payment_account(
    principal: PrincipalDependency, factory: FactoryDependency
) -> AccountDetails | None:
    require_owner(principal.user)
    async with factory() as db:
        return await bank_accounts.latest(db)


@router.post("/owner/payment-account", status_code=201)
async def publish_account(
    body: AccountDetails,
    key: CommandKey,
    principal: BusinessPrincipalDependency,
    factory: FactoryDependency,
    settings: SettingsDependency,
) -> Version:
    return await bank_accounts.publish(factory, settings, principal, key, body)
