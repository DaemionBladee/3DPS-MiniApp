"""One cgroup v2 policy for the host preflight and the isolated worker."""

from pathlib import Path

FILES = ("cpu.max", "memory.max", "pids.max", "memory.swap.max")


def enforced(raw: bytes) -> bool:
    try:
        cpu, memory, pids, swap = raw.splitlines()
        quota, period = cpu.split()
        if not all(field.isdigit() for field in (quota, period, memory, pids, swap)):
            return False
        return (
            0 < int(quota) <= int(period)
            and 0 < int(memory) <= 768 * 1024**2
            and 0 < int(pids) <= 32
            and int(swap) == 0
        )
    except ValueError:
        return False


def valid_evidence(values: object) -> bool:
    return (
        isinstance(values, list)
        and len(values) == len(FILES)
        and all(isinstance(v, str) and v.isascii() and len(v.splitlines()) == 1 for v in values)
        and enforced("\n".join(values).encode("ascii"))
    )


def verified_limits(root: Path = Path("/sys/fs/cgroup")) -> list[str]:
    """Docker's private cgroup namespace must expose this container's effective caps."""
    try:
        raw = b"".join((root / name).read_bytes() for name in FILES)
    except OSError:
        return []
    return raw.decode("ascii").splitlines() if enforced(raw) else []
