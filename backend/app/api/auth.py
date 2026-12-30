from __future__ import annotations

import hmac
import logging
import re
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.schemas import AuthResponse, CsrfResponse, StatusResponse, TelegramLogin, UserResponse
from app.core.config import Settings
from app.core.correlation import correlation_id
from app.core.errors import AuthError
from app.core.telegram import verify_init_data
from app.database.models import User
from app.services.auth import (
    Principal,
    csrf_token,
    establish_session,
    require_owner,
    resolve_session,
    revoke_session,
)

router = APIRouter(prefix="/api/v1")
logger = logging.getLogger("app.auth")

_LAX_PROBE = "__Host-3dps_lax_probe"
_PARTITION_PROBE = "__Host-3dps_partition_probe"


def _embedded_check(request: Request, settings: Settings) -> bool:
    return (
        settings.app_env == "staging"
        and settings.simulation_mode
        and request.headers.get("sec-fetch-site") == "same-origin"
    )


def _partitioned_cookie(response: Response, key: str, value: str, lifetime: int) -> None:
    # Python 3.12's cookie serializer predates Partitioned. Append only the
    # fixed flag to a single, separately serialized Set-Cookie field.
    cookie = Response()
    cookie.set_cookie(
        key, value, max_age=lifetime, secure=True, httponly=True, samesite="none", path="/"
    )
    response.headers.append("set-cookie", cookie.headers["set-cookie"] + "; Partitioned")


def probe_session_storage(request: Request, settings: Settings, response: Response) -> None:
    # The UI already checks /me before submitting a one-use proof. Neither
    # marker is a credential. No launch data or identity goes into a probe.
    if (
        request.method != "GET"
        or request.url.path != "/api/v1/auth/me"
        or not _embedded_check(request, settings)
        or len(request.headers.getlist("x-launch-fingerprint")) != 1
        or not re.fullmatch(r"[0-9a-f]{64}", request.headers["x-launch-fingerprint"])
    ):
        return
    response.set_cookie(
        _LAX_PROBE, "1", max_age=30, secure=True, httponly=True, samesite="lax", path="/"
    )
    _partitioned_cookie(response, _PARTITION_PROBE, "1", 30)


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    return cast(async_sessionmaker[AsyncSession], request.app.state.session_factory)


SettingsDependency = Annotated[Settings, Depends(get_settings)]
FactoryDependency = Annotated[async_sessionmaker[AsyncSession], Depends(get_factory)]


def user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        telegram_id=str(user.telegram_id),
        display_name=user.display_name,
        role=user.role,
    )


def auth_response(user: User, token: str, settings: Settings) -> AuthResponse:
    capabilities = [
        "auth.read_self",
        "auth.logout",
        "requests.read_own",
        "requests.create",
        "requests.edit_own",
        "requests.cancel_own",
    ]
    if user.role == "owner":
        capabilities.extend(["owner.auth_check", "requests.read_all", "requests.cancel_all"])
    return AuthResponse(
        user=user_response(user), capabilities=capabilities, csrf_token=csrf_token(token, settings)
    )


async def require_session(
    request: Request, settings: SettingsDependency, factory: FactoryDependency
) -> Principal:
    return await resolve_session(factory, settings, request.cookies.get(settings.cookie_name))


PrincipalDependency = Annotated[Principal, Depends(require_session)]


async def require_csrf_session(
    request: Request, principal: PrincipalDependency, settings: SettingsDependency
) -> Principal:
    supplied = request.headers.getlist("x-csrf-token")
    expected = csrf_token(principal.token, settings)
    if (
        len(supplied) != 1
        or not supplied[0].isascii()
        or not hmac.compare_digest(supplied[0], expected)
    ):
        raise AuthError(403, "csrf_invalid", "Refresh the Mini App before trying again.")
    return principal


WritePrincipalDependency = Annotated[Principal, Depends(require_csrf_session)]


@router.post("/auth/telegram", response_model=AuthResponse)
async def telegram_login(
    body: TelegramLogin,
    request: Request,
    response: Response,
    settings: SettingsDependency,
    factory: FactoryDependency,
) -> AuthResponse:
    verified = verify_init_data(
        body.init_data,
        settings.bot_token.get_secret_value(),
        max_age_seconds=settings.auth_max_age_seconds,
        future_skew_seconds=settings.auth_future_skew_seconds,
    )
    previous = request.cookies.get(settings.cookie_name)
    if previous and (len(previous) != 43 or not previous.isascii()):
        previous = None
    user, token = await establish_session(factory, settings, verified, previous)
    partitioned = (
        _embedded_check(request, settings)
        and request.cookies.get(_PARTITION_PROBE) == "1"
        and _LAX_PROBE not in request.cookies
    )
    if partitioned:
        _partitioned_cookie(response, settings.cookie_name, token, settings.session_ttl_seconds)
    else:
        response.set_cookie(
            key=settings.cookie_name,
            value=token,
            max_age=settings.session_ttl_seconds,
            secure=True,
            httponly=True,
            samesite="lax",
            path="/",
        )
    if settings.app_env == "staging":
        logger.info(
            "auth.cookie_mode mode=%s probe_returned=%s",
            "partitioned" if partitioned else "lax",
            _LAX_PROBE in request.cookies or _PARTITION_PROBE in request.cookies,
        )
    logger.info("auth.login_succeeded correlation=%s role=%s", correlation_id(), user.role)
    return auth_response(user, token, settings)


@router.get("/auth/me", response_model=AuthResponse)
async def me(
    request: Request, principal: PrincipalDependency, settings: SettingsDependency
) -> AuthResponse:
    # A WebView can retain another account's cookie. This optional comparison
    # can only reject restoration. A fresh login still requires verified initData.
    launches = request.headers.getlist("x-launch-fingerprint")
    if launches and (
        len(launches) != 1
        or not launches[0].isascii()
        or not hmac.compare_digest(launches[0], principal.session.init_data_hash)
    ):
        raise AuthError(401, "launch_changed", "Sign in with your current Telegram launch.")
    return auth_response(principal.user, principal.token, settings)


@router.get("/auth/csrf", response_model=CsrfResponse)
async def get_csrf(principal: PrincipalDependency, settings: SettingsDependency) -> CsrfResponse:
    return CsrfResponse(csrf_token=csrf_token(principal.token, settings))


@router.post("/auth/logout", status_code=204)
async def logout(
    response: Response,
    principal: WritePrincipalDependency,
    settings: SettingsDependency,
    factory: FactoryDependency,
) -> None:
    await revoke_session(factory, principal.session.id)
    response.delete_cookie(
        settings.cookie_name, path="/", secure=True, httponly=True, samesite="lax"
    )
    if settings.app_env == "staging":
        _partitioned_cookie(response, settings.cookie_name, "", 0)
    logger.info("auth.logout_succeeded correlation=%s", correlation_id())


@router.get("/owner/auth-check", response_model=StatusResponse)
async def owner_auth_check(principal: PrincipalDependency) -> StatusResponse:
    require_owner(principal.user)
    return StatusResponse()


@router.get("/auth/users/{user_id}", response_model=UserResponse)
async def own_auth_fixture(user_id: UUID, principal: PrincipalDependency) -> UserResponse:
    if user_id != principal.user.id:
        raise AuthError(404, "user_not_found", "This user could not be found.")
    return user_response(principal.user)


@router.get("/health", response_model=StatusResponse)
async def health() -> StatusResponse:
    return StatusResponse()
