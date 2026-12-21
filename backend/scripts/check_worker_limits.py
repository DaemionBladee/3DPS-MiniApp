"""Strict release preflight on the target Docker host, in addition to real workload tests."""

import asyncio
import json
import re
import sys

from app.analysis.cgroups import FILES, enforced
from app.analysis.profile_config import ENGINE_VERSION
from app.analysis.sandbox import SandboxFailure, command, container_arguments


async def verify(image: str) -> bool:
    if not re.fullmatch("sha256:[a-f0-9]{64}", image):
        return False
    try:
        values = await command(
            "run",
            "--rm",
            "--pull=never",
            # The scratch worker contains no shell utilities. Read the kernel
            # values independently of worker code, with site imports disabled.
            "--entrypoint=/usr/local/bin/python3",
            *container_arguments(image),
            "-ISB",
            "-c",
            "import sys; from pathlib import Path; "
            "sys.stdout.buffer.write(b''.join(Path(p).read_bytes() for p in sys.argv[1:]))",
            *(f"/sys/fs/cgroup/{name}" for name in FILES),
            timeout=75,
        )
        if not enforced(values):
            return False
        result = json.loads(
            await command(
                "run",
                "--rm",
                "--pull=never",
                *container_arguments(image),
                "--probe=limits",
                timeout=75,
            )
        )
        return bool(
            isinstance(result, dict)
            and result.get("engine_version") == ENGINE_VERSION
            and isinstance(result.get("probe"), dict)
            and result["probe"].get("cgroup_limits") == values.decode("ascii").splitlines()
        )
    except (SandboxFailure, ValueError, RecursionError):
        return False


if __name__ == "__main__":
    if len(sys.argv) != 2 or not asyncio.run(verify(sys.argv[1])):
        sys.exit("BLOCKED: cgroup v2 CPU, memory, swap and PID budgets were not verified.")
    print("Target container has bounded cgroup v2 CPU, memory, swap and PID budgets.")
