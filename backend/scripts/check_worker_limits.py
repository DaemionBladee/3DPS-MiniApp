"""Strict release preflight on the target Docker host, in addition to real workload tests."""

import asyncio
import re
import sys

from app.analysis.sandbox import SandboxFailure, command, container_arguments


def enforced(raw: bytes) -> bool:
    try:
        cpu, memory, pids = raw.splitlines()
        quota, period = map(int, cpu.split())
        return 0 < quota <= period and 0 < int(memory) <= 768 * 1024**2 and 0 < int(pids) <= 32
    except ValueError:
        return False


async def verify(image: str) -> bool:
    if not re.fullmatch("sha256:[a-f0-9]{64}", image):
        return False
    try:
        values = await command(
            "run",
            "--rm",
            "--pull=never",
            "--entrypoint=/bin/cat",
            *container_arguments(image),
            "/sys/fs/cgroup/cpu.max",
            "/sys/fs/cgroup/memory.max",
            "/sys/fs/cgroup/pids.max",
            timeout=75,
        )
    except SandboxFailure:
        return False
    return enforced(values)


if __name__ == "__main__":
    if len(sys.argv) != 2 or not asyncio.run(verify(sys.argv[1])):
        sys.exit("BLOCKED: cgroup v2 CPU, memory and PID budgets were not verified.")
    print("Target container has bounded cgroup v2 CPU, memory and PID budgets.")
