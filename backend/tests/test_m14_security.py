"""Kernel, parser, request and rate boundaries for M14."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import app.main as main
from app.analysis.cgroups import verified_limits
from app.analysis.sandbox import command, container_arguments
from app.intake.isolation import bounded_output
from app.main import CommandBodyMiddleware, PeerBudget


def test_parser_can_only_use_preopened_input(tmp_path):
    sample = tmp_path / "sample"
    sample.write_bytes(b"sample")
    code = """
import errno, os, socket, sys
sys.path.insert(0, sys.argv[1])
from app.intake.isolation import confine
with open(sys.argv[2], 'rb') as f:
    confine()
    assert f.read() == b'sample'
    for attempt in (lambda: open(sys.argv[2], 'rb'), socket.socket, os.fork):
        try:
            attempt()
        except OSError as exc:
            assert exc.errno == errno.EPERM
        else:
            raise AssertionError("missing parser restriction")
"""
    subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, Path(__file__).resolve().parents[1], sample],
        timeout=5,
        check=True,
        env={"PATH": os.defpath},
        close_fds=True,
    )


@pytest.mark.parametrize("overflow", [True, False])
async def test_parser_stops_at_output_or_time_budget(overflow):
    child = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-c",
        "import sys; sys.stdout.buffer.write(b'x' * 1000000)"
        if overflow
        else "import time; time.sleep(10)",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    with pytest.raises(ValueError if overflow else TimeoutError):
        await bounded_output(child, 4096, 2 if overflow else 0.05)
    assert child.returncode is not None


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("cpu.max", "max 100000"),
        ("cpu.max", "100001 100000"),
        ("cpu.max", "0 0"),
        ("memory.max", "max"),
        ("memory.max", "805306369"),
        ("memory.swap.max", "1"),
        ("pids.max", "33"),
        ("pids.max", "max"),
        ("pids.max", "-1"),
    ],
)
def test_cgroup_limits_fail_closed(tmp_path, name, value):
    for key, raw in {
        "cpu.max": "100000 100000",
        "memory.max": "805306368",
        "memory.swap.max": "0",
        "pids.max": "32",
    }.items():
        (tmp_path / key).write_text(raw + "\n")
    assert verified_limits(tmp_path)
    (tmp_path / name).write_text(value + "\n")
    assert not verified_limits(tmp_path)
    (tmp_path / name).unlink()
    assert not verified_limits(tmp_path)


async def test_real_worker_requires_cgroups_before_input():
    image = os.environ.get("M06_TEST_WORKER_IMAGE")
    if not image:
        pytest.skip("Requires actual immutable worker")
    args = [arg for arg in container_arguments(image) if not arg.startswith("--memory")]
    result = await command("run", "--rm", *args, timeout=75)
    assert json.loads(result) == {"error": "worker_limits_unverified", "retryable": False}


async def test_absolute_body_timeout():
    async def no_route(*_):
        raise AssertionError("Should not reach application")

    async def stall():
        await asyncio.sleep(2)

    responses = []

    async def send(message):
        responses.append(message)

    await CommandBodyMiddleware(no_route, timeout=0.01)(
        {"type": "http", "method": "POST", "path": "/", "headers": []}, stall, send
    )
    assert responses[0]["status"] == 408


async def test_ambiguous_command_length_rejected(client):
    for headers in [
        [("content-length", "2"), ("content-length", "2")],
        [("content-length", "2"), ("transfer-encoding", "chunked")],
        [("content-length", "3")],
    ]:
        result = await client.post("/api/v1/requests", headers=headers, content=b"{}")
        assert result.status_code == 400


async def test_peer_burst_is_bounded_before_business_logic(client, monkeypatch):
    monkeypatch.setattr(main, "time", SimpleNamespace(monotonic=lambda: 100))
    results = await asyncio.gather(
        *[
            client.get("/api/v1/nonexistent", headers={"X-Forwarded-For": f"192.0.2.{n}"})
            for n in range(144)
        ]
    )
    assert sum(r.status_code == 404 for r in results) == 120
    limited = [r for r in results if r.status_code == 429]
    assert len(limited) == 24
    assert all(
        r.headers["retry-after"] and r.headers["cache-control"] == "no-store" for r in limited
    )
    budget = PeerBudget(peers=1)
    assert budget.admit("a") and not budget.admit("b")
    monkeypatch.setattr(main.time, "monotonic", lambda: 112)
    assert budget.admit("b") and len(budget.entries) == 1


@pytest.mark.parametrize(
    ("profile", "response"),
    [
        ("model", b'{"error":"secret","status":200}'),
        ("model", b'{"format":"stl","mime":"text/html","details":{}}'),
        ("model", b'{"format":"obj","mime":"model/obj","details":{"path":"hidden"}}'),
        ("model", b'{"format":"txt","mime":"text/plain","details":{}}'),
        ("model", b'{"format":"3mf","mime":"model/3mf","details":{"declared_unit":"unknown"}}'),
        ("reference", b'{"format":"png","mime":"image/png","details":{"width":true,"height":1}}'),
        ("reference", b'{"format":"txt","format":"txt","mime":"text/plain","details":{}}'),
        ("model", b'["truncated"'),
    ],
)
def test_untrusted_parser_response_fails_closed(profile, response):
    from app.intake.validation import InvalidModel, checked_result

    with pytest.raises(InvalidModel) as error:
        checked_result(response, profile)
    assert error.value.status == 422
    assert error.value.code == "invalid_model"


@pytest.mark.parametrize(
    ("environment", "url"),
    [
        ("staging", "127.0.0.1/3dps_test_browser"),
        ("production", "127.0.0.1/3dps_test_browser"),
        ("development", "127.0.0.1/3dps_test_browser"),
        ("test", "db/3dps_test_browser"),
        ("test", "localhost/3dps_live"),
        ("test", "localhost/3dps_test_browser?host=db"),
    ],
)
def test_cli_never_relaxes_staging(monkeypatch, environment, url):
    from app.analysis.sandbox import fixture_allowed
    from tests.conftest import make_settings

    settings = make_settings("postgresql+asyncpg://" + url, app_env=environment)
    monkeypatch.setenv("M14_SYNTHETIC_FIXTURES", "1")
    assert not fixture_allowed(settings)


async def test_size_alert_uses_only_status_time_and_trace(client, caplog):
    response = await client.post("/api/v1/secret-probe", json={"token": "secret-canary" * 4096})
    assert response.status_code == 413
    assert "security.response status=413" in caplog.text
    assert response.headers["x-correlation-id"] in caplog.text
    assert "secret-canary" not in caplog.text and "secret-probe" not in caplog.text


@pytest.mark.parametrize("exit_code", [125, 137])
async def test_cpu_probe_distinguishes_launch_failure_from_sigkill(monkeypatch, exit_code):
    from app.analysis import sandbox

    # Only test status interpretation here. The kernel test uses the real image.
    monkeypatch.setattr(sandbox, "DOCKER", (sys.executable, "-I", "-c"))
    exit_program = f"raise SystemExit({exit_code})"
    if exit_code == 125:
        with pytest.raises(sandbox.SandboxFailure, match="worker_crashed"):
            await sandbox.command(exit_program, expected_exit=137)
    else:
        assert await sandbox.command(exit_program, expected_exit=137) == b""


def test_no_parsing_if_seccomp_cannot_load(monkeypatch, tmp_path, capsys):
    from app.intake import isolation, validation

    def unavailable(*args):
        raise OSError("unavailable")

    def no_parser(*args):
        pytest.fail("Parser ran without confinement")

    sample = tmp_path / "synthetic.txt"
    sample.write_text("synthetic")
    monkeypatch.setattr(isolation.ctypes, "CDLL", unavailable)
    monkeypatch.setattr(validation, "inspect", no_parser)
    monkeypatch.setattr(validation.resource, "setrlimit", lambda *_: None)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "argv", ["validation.py", str(sample), "{}", "1", "model"])
    validation.main()
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_model", "status": 422}
