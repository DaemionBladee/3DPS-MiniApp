"""Owner-managed destination revisions. Order links never change once displayed."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.order_schemas import AccountDetails, Version
from app.core.config import Settings
from app.database.models import User
from app.database.payment_models import BankAccount
from app.pricing.configuration import configuration_lock
from app.services.auth import Principal, require_owner
from app.services.order_records import conflict
from app.services.pricing import require_simulation
from app.services.transactions import execute_command


async def latest(db: AsyncSession) -> AccountDetails | None:
    row = await db.scalar(select(BankAccount).order_by(BankAccount.version.desc()).limit(1))
    return AccountDetails.model_validate(row, from_attributes=True) if row else None


async def publish(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    principal: Principal,
    key: str,
    body: AccountDetails,
) -> Version:
    require_simulation(settings)

    async def authorize(_db: AsyncSession, user: User) -> None:
        require_owner(user)

    async def apply(db: AsyncSession, user: User) -> Version:
        require_owner(user)
        await configuration_lock(db)
        current = await latest(db)
        if body.version != (current.version if current else 0):
            raise conflict("account_changed", "Refresh bank details before saving.")
        version = body.version + 1
        db.add(
            BankAccount(version=version, created_by=user.id, **body.model_dump(exclude={"version"}))
        )
        return Version(version=version)

    return await execute_command(
        factory,
        settings,
        principal,
        "orders.bank_account",
        key,
        body.model_dump(),
        Version,
        apply,
        authorize,
    )
