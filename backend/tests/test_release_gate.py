"""Exercise the staging decision without Docker access or a live advisory feed."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize("blocked", ["", "api", "db", "worker", "scanner", "limits"])
def test_release_requires_all_scans_and_worker_limits(tmp_path, blocked):
    root = Path(__file__).resolve().parents[2]
    gate = tmp_path / "staging" / "release-check.sh"
    gate.parent.mkdir()
    shutil.copy2(root / "staging" / gate.name, gate)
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
