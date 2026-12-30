from __future__ import annotations

import asyncio
import logging
import re
import time
from collections import OrderedDict
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.datastructures import Headers
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.analysis import router as analysis_router
from app.api.auth import probe_session_storage, require_csrf_session, require_session, router
from app.api.business import router as business_router
from app.api.communications import router as communications_router
from app.api.design import router as design_router
from app.api.intake import router as intake_router
from app.api.inventory import router as inventory_router
from app.api.orders import router as orders_router
from app.api.pricing import router as pricing_router
from app.api.production import router as production_router
from app.api.quotations import router as quotations_router
from app.api.scheduling import router as scheduling_router
from app.api.schemas import ErrorResponse
from app.core.config import Settings
from app.core.correlation import correlation_id, request_id
from app.core.errors import AuthError
from app.core.inputs import validate_command, validate_text
from app.core.request_security import check_browser_headers
from app.database.session import build_database
from app.intake.storage import LocalPrivateStorage
from app.services.auth import consume_auth_rate_limit

logger = logging.getLogger("app.security")


def configure_service_logs() -> None:
    # Uvicorn configures its own loggers only. Respect an existing host handler.
    service = logging.getLogger("app")
    if not service.hasHandlers():
        service.addHandler(logging.StreamHandler())
        service.setLevel(logging.INFO)


def error_response(status: int, code: str, message: str) -> JSONResponse:
    headers = {"Cache-Control": "no-store", "Pragma": "no-cache", "X-Content-Type-Options": "nosniff"}
    if status == 429:
        headers["Retry-After"] = "60"
    return JSONResponse(
        status_code=status,
        content=ErrorResponse(
            code=code, message=message, correlation_id=str(correlation_id())
        ).model_dump(),
        headers=headers,
    )


class PeerBudget:
    """A bounded per-process burst limit in front of database-backed action limits."""

    def __init__(self, burst: int = 120, per_second: int = 10, peers: int = 4096) -> None:
        self.burst, self.per_second, self.peers = burst, per_second, peers
        self.entries: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def admit(self, peer: str) -> bool:
        now = time.monotonic()
        entry = self.entries.pop(peer, None)
        if entry is None and len(self.entries) >= self.peers:
            _, (_, oldest) = next(iter(self.entries.items()))
            if now - oldest < self.burst / self.per_second:
                return False
            self.entries.popitem(last=False)
        tokens, last = entry or (float(self.burst), now)
        remaining = min(self.burst, tokens + (now - last) * self.per_second)
        accepted = remaining >= 1
        self.entries[peer] = (remaining - int(accepted), now)
        return accepted


class CommandBodyMiddleware:
    """Apply limits by default, even on new routes and chunked requests."""

    def __init__(self, app: ASGIApp, timeout: float = 15) -> None:
        self.app = app
        self.timeout = timeout

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in {"GET", "HEAD", "OPTIONS"}:
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        headers = Headers(raw=scope.get("headers", []))
        if len(headers.getlist("content-type")) > 1:
            await error_response(415, "invalid_media_type", "Specify one content type.")(
                scope, receive, send
            )
            return
        lengths = headers.getlist("content-length")
        if lengths:
            if (
                len(lengths) != 1
                or not re.fullmatch("[0-9]{1,10}", lengths[0])
                or "transfer-encoding" in headers
            ):
                await error_response(400, "invalid_length", "Invalid request length.")(
                    scope, receive, send
                )
                return
        # File routes authorize and count the raw stream against a reserved quota.
        if scope["method"] == "POST" and re.fullmatch(
            r"/api/v1/requests/[0-9a-fA-F-]{36}/(?:design/)?files", path
        ):
            await self.app(scope, receive, send)
            return
        receipt = scope["method"] == "POST" and re.fullmatch(
            r"/api/v1/orders/[0-9a-fA-F-]{36}/checkout", path
        )
        limit = 710_000 if receipt else 32_768
        if lengths and int(lengths[0]) > limit:
            await error_response(413, "request_too_large", "Request is too large.")(
                scope, receive, send
            )
            return
        buffer = bytearray()
        deadline = asyncio.get_running_loop().time() + self.timeout
        while True:
            try:
                async with asyncio.timeout_at(deadline):
                    message = await receive()
            except TimeoutError:
                await error_response(408, "body_timeout", "Request timed out.")(scope, receive, send)
                return
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(buffer) + len(chunk) > limit:
                await error_response(413, "request_too_large", "Request is too large.")(
                    scope, receive, send
                )
                return
            buffer.extend(chunk)
            if not message.get("more_body", False):
                break
        if lengths and len(buffer) != int(lengths[0]):
            await error_response(400, "invalid_length", "Invalid request length.")(
                scope, receive, send
            )
            return
        body = bytes(buffer)
        if body:
            if (
                headers.get("content-type", "").split(";", 1)[0].strip().lower()
                != "application/json"
            ):
                await error_response(415, "json_required", "Commands require JSON.")(
                    scope, receive, send
                )
                return
            try:
                validate_command(body)
            except (ValueError, RecursionError):
                await error_response(422, "validation_error", "The request format is invalid.")(
                    scope, receive, send
                )
                return
        consumed = False

        async def replay() -> Message:
            nonlocal consumed
            if not consumed:
                consumed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


class RequestBoundary:
    """Apply a default budget to every write, including future routes."""

    def __init__(self, app: ASGIApp) -> None:
        self.dispatch = CommandBodyMiddleware(app)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.dispatch(scope, receive, send)
            return

        trace = uuid4()
        token = request_id.set(trace)
        started = time.monotonic()
        status = 500

        async def observed(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", []).append((b"x-correlation-id", str(trace).encode()))
            await send(message)

        try:
            await self.dispatch(scope, receive, observed)
        finally:
            # Only server-defined endpoint names. Never log paths, bodies, IDs or headers.
            endpoint = getattr(scope.get("endpoint"), "__name__", "unrouted")
            logger.log(
                logging.WARNING if status == 429 or status >= 500 else logging.INFO,
                "http_request endpoint=%s status=%d duration_ms=%d correlation=%s",
                endpoint,
                status,
                (time.monotonic() - started) * 1000,
                trace,
            )
            if status in {408, 413, 429} or status >= 500:
                logger.warning(
                    "security.response status=%d elapsed_ms=%d correlation=%s",
                    status, int(1000 * (time.monotonic() - started)), trace,
                )
            request_id.reset(token)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Uvicorn factory: `uvicorn app.main:create_app --factory`.

    Passing explicit Settings supports isolated tests/OpenAPI generation without
    loading a production credential or making import-time DB/network calls.
    """
    settings = settings or Settings()
    if settings.app_env in {"production", "staging"}:
        configure_service_logs()
    engine, factory = build_database(settings)
    storage = LocalPrivateStorage(settings.storage_root)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            try:
                async with engine.connect() as connection:
                    await connection.execute(text("SELECT 1"))
            except SQLAlchemyError:
                raise RuntimeError(
                    "PostgreSQL is unavailable; check private configuration and migrations."
                ) from None
            await storage.prepare()
            yield
        finally:
            await engine.dispose()

    app = FastAPI(
        title="3DPS Mini App API",
        version="0.7.0",
        lifespan=lifespan,
        docs_url=None if settings.app_env == "production" else "/docs",
        redoc_url=None,
        responses={
            401: {"model": ErrorResponse},
            403: {"model": ErrorResponse},
            404: {"model": ErrorResponse},
            409: {"model": ErrorResponse},
            415: {"model": ErrorResponse},
            413: {"model": ErrorResponse},
            503: {"model": ErrorResponse},
            422: {"model": ErrorResponse},
            429: {"model": ErrorResponse},
        },
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = factory
    app.state.storage = storage

    @app.exception_handler(AuthError)
    async def handle_auth_error(request: Request, error: AuthError) -> JSONResponse:
        logger.info(
            "auth.request_rejected code=%s status=%s correlation=%s",
            error.code,
            error.status,
            correlation_id(),
        )
        response = error_response(error.status, error.code, error.message)
        if error.status == 401:
            probe_session_storage(request, settings, response)
        return response

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, _error: RequestValidationError
    ) -> JSONResponse:
        # Pydantic errors contain the rejected input. Never echo initData/tokens.
        return error_response(422, "validation_error", "The request format is invalid.")

    @app.exception_handler(SQLAlchemyError)
    async def handle_database_error(_request: Request, _error: SQLAlchemyError) -> JSONResponse:
        logger.error("auth.database_unavailable correlation=%s", correlation_id())
        return error_response(
            503, "service_unavailable", "The service is unavailable. Please try again."
        )

    budget = PeerBudget()

    @app.middleware("http")
    async def security_boundary(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        try:
            peer = request.client.host if request.client else "unknown"
            if not budget.admit(peer):
                raise AuthError(429, "rate_limited", "Too many requests. Try again later.")
            auth_path = (
                request.url.path.startswith("/api/v1/auth/")
                or request.url.path == "/api/v1/owner/auth-check"
            )
            if auth_path:
                # Client address is the transport peer. Forwarded headers never
                # select an identity/rate bucket in application code.
                await consume_auth_rate_limit(
                    factory, settings, peer, login=request.url.path == "/api/v1/auth/telegram"
                )
            unsafe = request.method not in {"GET", "HEAD", "OPTIONS"}
            opaque_origin = check_browser_headers(request.headers, settings.origin, unsafe=unsafe)
            if len(request.query_params) != len(request.query_params.multi_items()):
                raise AuthError(422, "ambiguous_query", "Specify each parameter only once.")
            try:
                for name, value in request.query_params.items():
                    validate_text(name)
                    validate_text(value)
            except ValueError:
                raise AuthError(422, "invalid_query", "Invalid query parameter.") from None
            if unsafe:
                if any(
                    len(request.headers.getlist(name)) > 1
                    for name in (
                        "idempotency-key",
                        "x-file-name",
                        "x-file-size",
                        "x-content-sha256",
                    )
                ):
                    raise AuthError(
                        422, "ambiguous_header", "Specify each command header only once."
                    )
                if request.url.path == "/api/v1/auth/telegram" and (
                    len(request.headers.getlist("content-type")) != 1
                    or request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                    != "application/json"
                ):
                    raise AuthError(415, "json_required", "Authentication requires a JSON request.")
                if opaque_origin and not (
                    request.method == "POST" and request.url.path == "/api/v1/auth/telegram"
                ):
                    # An opaque origin is never a session/CSRF exemption, even
                    # for a route that accidentally omits its write dependency.
                    principal = await require_session(request, settings, factory)
                    await require_csrf_session(request, principal, settings)
                # JSON login still reaches the unchanged HMAC/freshness/replay
                # verification before any user/session mutation can occur.
            response = await call_next(request)
        except AuthError as error:
            logger.info(
                "auth.request_rejected code=%s status=%s correlation=%s",
                error.code,
                error.status,
                correlation_id(),
            )
            response = error_response(error.status, error.code, error.message)
        except SQLAlchemyError:
            logger.error("auth.database_unavailable correlation=%s", correlation_id())
            response = error_response(
                503, "service_unavailable", "The service is unavailable. Please try again."
            )
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.scope["path"].startswith("/api/"):
            response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'; sandbox"
            )
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    allowed_hosts = [urlsplit(settings.origin).hostname or "localhost"]
    if settings.app_env in {"development", "test"}:
        allowed_hosts.extend(["localhost", "127.0.0.1", "[::1]"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts, www_redirect=False)
    app.add_middleware(RequestBoundary)
    app.include_router(router)
    app.include_router(business_router)
    app.include_router(communications_router)
    app.include_router(intake_router)
    app.include_router(design_router)
    app.include_router(analysis_router)
    app.include_router(pricing_router)
    app.include_router(quotations_router)
    app.include_router(orders_router)
    app.include_router(scheduling_router)
    app.include_router(production_router)
    app.include_router(inventory_router)
    return app
