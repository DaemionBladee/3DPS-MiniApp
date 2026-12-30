import hashlib
import hmac
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AuthError
from app.services.auth import Principal, increment_rate_counter


async def consume_rate(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    principal: Principal,
    scope: Literal["intake", "upload", "file_read"],
) -> None:
    key = hmac.new(
        settings.session_secret.get_secret_value().encode(),
        f"m04:{scope}:{principal.user.id}".encode(),
        hashlib.sha256,
    ).hexdigest()
    now = datetime.now(UTC)
    limit = settings.upload_rate_limit if scope == "upload" else settings.intake_rate_limit
    async with factory() as database, database.begin():
        count = await increment_rate_counter(database, key, now, settings.intake_rate_window_seconds)
    if count > limit:
        raise AuthError(
            429, "intake_rate_limited", "Too many intake requests. Wait before trying again."
        )
