"""Exercise the staging decision without Docker access or a live advisory feed."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize("blocked", ["", "api", "db", "worker", "scanner", "limits"])
def test_release_requires_all_scans_and_worker_limits(tmp_path, blocked):
    root = Path(__file__).resolve().parents[2]
    gate = tmp_path / "deploy" / "staging" / "release-check.sh"
    gate.parent.mkdir(parents=True)
    shutil.copy2(root / "deploy" / "staging" / gate.name, gate)
    images = {
        name: "sha256:" + char * 64
        for name, char in zip(("api", "db", "worker"), "abc", strict=True)
    }
    commands = {
        "docker": 'echo "${!#}"',
        "python": '[[ "$1" == backend/scripts/check_worker_limits.py && "$BLOCKED" != limits ]]',
        "trivy": """
echo "${!#}" >> calls
[[ " $* " == *" --severity HIGH,CRITICAL "* && " $* " == *" --exit-code 1 "* ]] || exit 2
[[ "$BLOCKED" == scanner && "$1" == fs ]] && exit 2
[[ "${!#}" != "$FINDING" ]]
""",
    }
    for name, body in commands.items():
        tool = tmp_path / name
        tool.write_text("#!/bin/bash\n" + body + "\n")
        tool.chmod(0o700)
    result = subprocess.run(
        [str(gate)],
        env={
            "PATH": f"{tmp_path}:{os.defpath}",
            "M14_API_IMAGE": images["api"],
            "M14_DB_IMAGE": images["db"],
            "M06_TEST_WORKER_IMAGE": images["worker"],
            "BLOCKED": blocked,
            "FINDING": images.get(blocked, ""),
        },
        timeout=10,
    )
    assert result.returncode == int(bool(blocked))
    assert (tmp_path / "calls").read_text().splitlines() == [".", *images.values()]


@pytest.mark.parametrize(
    "swap,match,expected", [("0", True, True), ("1", True, False), ("0", False, False)]
)
async def test_independent_cgroup_reader(tmp_path, monkeypatch, swap, match, expected):
    import json
    import sys

    from scripts import check_worker_limits as limits

    fields = ["100000 100000", "805306368", "32", swap]
    for name, value in zip(limits.FILES, fields, strict=True):
        (tmp_path / name).write_text(value + "\n")

    async def run(*args, timeout):
        if args[-1] == "--probe=limits":
            return json.dumps(
                {
                    "engine_version": limits.ENGINE_VERSION,
                    "probe": {"cgroup_limits": fields if match else []},
                }
            ).encode()
        assert "--entrypoint=/usr/local/bin/python3" in args
        assert args[-len(fields) :] == tuple(f"/sys/fs/cgroup/{name}" for name in limits.FILES)
        return subprocess.check_output(
            [
                sys.executable,
                *args[args.index("-ISB") : -len(fields)],
                *(str(tmp_path / name) for name in limits.FILES),
            ],
            timeout=timeout,
        )

    monkeypatch.setattr(limits, "command", run)
    assert await limits.verify("sha256:" + "a" * 64) is expected
