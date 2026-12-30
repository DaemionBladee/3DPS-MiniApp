"""Defensive HTTP contracts exercised against the real ASGI stack and PostgreSQL."""

import asyncio
import hashlib
import io
import logging
import os
import re
import time
import zipfile
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.intake.storage import CHUNK_BYTES, LocalPrivateStorage, read_chunks
from app.intake.validation import InvalidModel, inspect
from tests.api_helpers import command, headers
from tests.model_fixtures import MODEL_XML, RELS, TYPES, three_mf
from tests.signing import ORIGIN, OWNER_ID
from tests.test_model_validation import LIMITS


async def test_verified_stream_closes_on_completion_or_early_stop():
    data = b"a" * CHUNK_BYTES + b"end"
    handle = io.BytesIO(data)
    assert [part async for part in read_chunks(handle)] == [data[:-3], b"end"]
    assert handle.closed

    handle = io.BytesIO(data)
    stream = read_chunks(handle)
    await anext(stream)
    await stream.aclose()
    assert handle.closed


async def test_authenticated_surface_and_csrf(client, app):
    """New write endpoints must also pass, even if their payload would be invalid."""
    operations = [
        (method.upper(), re.sub(r"{[^}]+}", str(uuid4()), path))
        for path, methods in app.openapi()["paths"].items()
        if path not in {"/api/v1/auth/telegram", "/api/v1/health"}
        for method in methods
    ]
    # Keep the anonymous route sweep independent of the signed-in peer's burst budget.
    async with AsyncClient(
        transport=ASGITransport(app=app, client=("192.0.2.15", 12345)),
        base_url=ORIGIN,
        headers={"Origin": ORIGIN},
    ) as anonymous:
        for method, path in operations:
            response = await anonymous.request(method, path)
            assert response.status_code == 401, (method, path, response.status_code)
    await headers(client)
    for method, path in operations:
        if method != "GET":
            response = await client.request(method, path, json={})
            assert response.status_code == 403, (method, path, response.status_code)
        elif path.startswith("/api/v1/owner/") or path == "/api/v1/ready":
            params = {"stage_kind": "printing"} if path.endswith("/hypothetical-policy") else {}
            response = await client.get(path, params=params)
            assert response.status_code == 403, (path, response.status_code)


async def test_command_stream_budget_and_safe_logs(client, caplog):
    caplog.set_level(logging.INFO, logger="app.security")
    rid = str(uuid4())
    for path in (
        "notifications/preferences",
        f"support/{rid}",
        f"owner/production/{rid}",
        f"owner/quotations/{rid}",
        f"orders/{rid}/checkout",
        "future-command",
    ):

        async def chunks(path=path):
            yield b"private-canary"
            yield bytes(710000 if path.startswith("orders/") else 32768)
            raise AssertionError("The API must stop reading over-budget bodies")

        response = await client.post("/api/v1/" + path, content=chunks())
        assert response.status_code == 413
        trace = response.headers["X-Correlation-ID"]
        assert trace == response.json()["correlation_id"] and trace in caplog.text
        assert response.headers["cache-control"] == "no-store"
    assert "private-canary" not in caplog.text and rid not in caplog.text


async def test_parallel_writes_share_budget_and_commit_once(client, app):
    app.state.settings.intake_rate_limit = 4
    auth = await headers(client)
    body = dict(service_type="printing")
    results = await asyncio.gather(
        *(client.post("/api/v1/requests", json=body, headers=auth) for _ in range(12))
    )
    accepted = [r for r in results if r.status_code == 201]
    assert len(accepted) == 4 and len({r.json()["request"]["id"] for r in accepted}) == 1
    assert sum(r.status_code == 429 and bool(r.headers["Retry-After"]) for r in results) == 8
    async with app.state.session_factory() as db:
        for table in (
            "service_requests",
            "audit_logs",
            "notification_outbox",
            "idempotency_records",
        ):
            assert await db.scalar(text(f"SELECT count(*) FROM {table}")) == 1
    owner = await headers(client, OWNER_ID)
    result = await client.post("/api/v1/requests", json=body, headers=command(owner))
    assert result.status_code != 429


async def test_concurrent_read_rehearsal(client, app):
    await headers(client, OWNER_ID)
    endpoints = ["ready", "notifications", "owner/reports/summary?mode=simulation", "support"]
    durations = []

    async def request(path):
        start = time.perf_counter()
        r = await client.get("/api/v1/" + path)
        durations.append(time.perf_counter() - start)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
        return r.headers["X-Correlation-ID"]

    started = time.perf_counter()
    traces = set()
    for _ in range(8):
        traces.update(await asyncio.gather(*(request(path) for path in endpoints * 3)))
    assert len(traces) == 96
    print(
        f"ASGI reads=96 concurrency=12 elapsed={time.perf_counter() - started:.2f}s p95={sorted(durations)[91] * 1000:.1f}ms"
    )


def test_archive_complexity_and_unsupported_compression():
    deep = three_mf(
        {
            "[Content_Types].xml": TYPES,
            "_rels/.rels": RELS,
            "3D/3dmodel.model": MODEL_XML.replace(
                b"<resources>", b"<resources>" + b"<a>" * 33 + b"</a>" * 33
            ),
        }
    )
    with pytest.raises(InvalidModel, match="archive_xml_limit"):
        inspect(io.BytesIO(deep), len(deep), LIMITS)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_BZIP2) as archive:
        archive.writestr("[Content_Types].xml", TYPES)
    with pytest.raises(InvalidModel, match="unsafe_archive_path"):
        inspect(io.BytesIO(stream.getvalue()), stream.tell(), LIMITS)


async def test_ready_store_rejects_linked_or_non_regular_objects(tmp_path):
    store = LocalPrivateStorage(tmp_path / "objects")
    await store.prepare()
    key = uuid4().hex
    path = store.path("ready", key)
    original = tmp_path / "private"
    original.write_bytes(b"test")
    digest = hashlib.sha256(b"test").hexdigest()
    path.hardlink_to(original)
    with pytest.raises(OSError):
        await store.verify(key, 4, digest)
    path.unlink()
    os.mkfifo(path)
    with pytest.raises(OSError):
        await asyncio.wait_for(store.verify(key, 4, digest), timeout=2)
    path.unlink()
    path.parent.rename(tmp_path / "old")
    path.parent.symlink_to(tmp_path)
    original.rename(tmp_path / key)
    with pytest.raises(OSError):
        await store.verify(key, 4, digest)


async def test_operator_signals_are_aggregate_and_fail_closed(client, app, tmp_path, caplog):
    from scripts.check_operations import LIMITS, collect

    caplog.set_level(logging.INFO, logger="app.security")
    for _ in range(10):
        assert (await client.get("/api/v1/orders?search=private-canary")).status_code == 401
    marker = tmp_path / "backup-ok"
    signals = await collect(app.state.engine, app.state.storage.root, marker, caplog.messages)
    assert signals["backup_overdue"] and signals["access_denials"] == LIMITS["access_denials"]
    assert "private-canary" not in caplog.text
    marker.touch()
    signals = await collect(
        app.state.engine,
        app.state.storage.root,
        marker,
        [
            "http_request endpoint=verification status=409 duration_ms=5000 correlation=synthetic",
            "http_request endpoint=unrouted status=503 duration_ms=10 correlation=synthetic",
        ],
    )
    assert not signals["backup_overdue"] and signals["slow_requests"] == 1
    assert signals["verification_errors"] == signals["server_errors"] == 1
    assert all(type(v) is int for v in signals.values())


async def test_private_session_ids_are_absent_from_logs(client, caplog):
    caplog.set_level(logging.INFO, logger="app.auth")
    caplog.set_level(logging.INFO, logger="app.security")
    auth = await headers(client)
    uid = (await client.get("/api/v1/auth/me")).json()["user"]["id"]
    result = await client.post("/api/v1/auth/logout", headers=auth)
    assert result.status_code == 204
    assert (
        "auth.logout_succeeded" in caplog.text and result.headers["X-Correlation-ID"] in caplog.text
    )
    assert uid not in caplog.text and auth["X-CSRF-Token"] not in caplog.text


def test_release_requires_aggregate_worker_limits(tmp_path):
    from app.analysis.cgroups import FILES, enforced, verified_limits

    valid = b"100000 100000\n805306368\n32\n0\n"
    assert enforced(valid)
    assert verified_limits(tmp_path) == []
    for name, line in zip(FILES, valid.splitlines(keepends=True), strict=True):
        (tmp_path / name).write_bytes(line)
    assert verified_limits(tmp_path) == valid.decode().splitlines()
    for invalid in (
        b"",
        b"max 100000\n805306368\n32\n0",
        b"100000 100000\nmax\n32\n0",
        b"100000 100000\n805306368\nmax\n0",
        b"100000 100000\n805306369\n32\n0",
        b"200000 100000\n805306368\n32\n0",
        b"100000 100000\n805306368\n33\n0",
        b"100000 100000\n805306368\n32",
        b"100000 100000\n805306368\n32\nmax",
        b"100000 100000\n805306368\n32\n1",
        valid + b"unexpected",
    ):
        assert not enforced(invalid)


async def test_stalled_command_is_never_dispatched():
    from unittest.mock import AsyncMock

    from app.main import RequestBoundary

    downstream = AsyncMock()
    receive = AsyncMock(side_effect=TimeoutError)
    send = AsyncMock()
    await RequestBoundary(downstream)(
        {"type": "http", "method": "POST", "path": "/api/v1/support/unknown"}, receive, send
    )
    downstream.assert_not_awaited()
    response = send.await_args_list[0].args[0]
    assert response["status"] == 408
    assert dict(response["headers"])[b"x-correlation-id"]


@pytest.mark.parametrize(
    "setting",
    [
        "simulation_mode",
        "binding_quotes_enabled",
        "auto_quote_enabled",
        "payment_policy_approved",
        "live_payments_enabled",
        "real_printing_enabled",
        "development_auth_enabled",
    ],
)
def test_staging_rejects_live_or_mock_overrides(setting):
    from pydantic import ValidationError

    from tests.conftest import make_settings

    with pytest.raises(ValidationError, match="live and mock-auth gates must stay disabled"):
        make_settings(
            "postgresql+asyncpg://test:test@127.0.0.1/3dps_test_settings",
            app_env="staging",
            **{setting: setting != "simulation_mode"},
        )


def test_only_disposable_loopback_databases_allow_synthetic_worker_mode(monkeypatch):
    from app.analysis.sandbox import fixture_allowed
    from tests.conftest import make_settings

    local = "postgresql+asyncpg://test:test@127.0.0.1/3dps_test_fixture"
    monkeypatch.delenv("M14_SYNTHETIC_FIXTURES", raising=False)
    assert not fixture_allowed(make_settings(local))
    monkeypatch.setenv("M14_SYNTHETIC_FIXTURES", "1")
    assert fixture_allowed(make_settings(local))
    for env in ("development", "staging", "production"):
        assert not fixture_allowed(make_settings(local, app_env=env))
    for unsafe in (
        local.replace("127.0.0.1", "db.example"),
        local.replace("3dps_test_fixture", "workshop"),
        local + "?host=db.example",
    ):
        assert not fixture_allowed(make_settings(unsafe))


def test_worker_rejects_missing_or_fixture_only_evidence_before_publication():
    import json

    from app.analysis.sandbox import SandboxFailure, check_result_limits

    limits = ["100000 100000", "805306368", "32", "0"]
    check_result_limits(json.dumps({"sandbox": {"cgroup_limits": limits}}).encode())
    for value in (None, {}, [], limits[:-1], limits[:3] + ["max"], limits[:3] + [0]):
        with pytest.raises(SandboxFailure, match="worker_limits_unverified"):
            check_result_limits(json.dumps({"sandbox": {"cgroup_limits": value}}).encode())
    with pytest.raises(SandboxFailure, match="output_verification_failed"):
        check_result_limits(b"invalid")


@pytest.mark.parametrize("previous_version", ["2.5.0+UNKNOWN", "2.9.4+UNKNOWN"])
async def test_updated_engine_requires_new_profile_revision(app, monkeypatch, previous_version):
    from app.analysis import registry
    from app.database.analysis_models import SlicerProfile

    image = "sha256:" + "a" * 64
    executable = "b" * 64
    async with app.state.session_factory() as db, db.begin():
        with monkeypatch.context() as old:
            old.setattr(registry, "ENGINE_VERSION", previous_version)
            original = await registry.seed_profiles(db, image, executable, 1)
        with pytest.raises(ValueError, match="different provenance"):
            await registry.seed_profiles(db, image, executable, 1)
        latest = await registry.seed_profiles(db, "sha256:" + "c" * 64, "d" * 64, 2)
        assert len(latest) == 4 and set(original).isdisjoint(latest)
        for profile_id in original:
            previous = await db.get(SlicerProfile, profile_id)
            assert previous.engine_version == previous_version and previous.worker_image == image
            with pytest.raises(ValueError, match="unsafe_profile"):
                registry.safe_profile(previous)
        for profile_id in latest:
            registry.safe_profile(await db.get(SlicerProfile, profile_id))
