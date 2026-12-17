"""Read-only operational check. Pipe one five-minute window of application logs to stdin."""

import argparse
import asyncio
import json
import re
import shutil
import sys
import time
from collections.abc import Iterable
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings
from app.database.session import build_database

REQUEST = re.compile(r"\bhttp_request endpoint=(\w+) status=(\d{3}) duration_ms=(\d+) correlation=")
COUNTS = text("""
SELECT
 (SELECT count(*) FROM processing_tasks WHERE state='leased' AND lease_expires_at < now()) expired_leases,
 (SELECT count(*) FROM processing_tasks WHERE state='failed'
    AND completed_at >= now() - interval '5 minutes') worker_failures,
 (SELECT count(*) FROM notification_outbox WHERE status='dead') stopped_alerts,
 (SELECT count(*) FROM order_events WHERE action='reject'
    AND created_at >= now() - interval '5 minutes') rejected_proofs
""")

# Thresholds are early warnings for the single-owner simulator.
LIMITS = {
    "access_denials": 10,
    "rate_limited": 5,
    "verification_errors": 3,
    "server_errors": 1,
    "expired_leases": 1,
    "worker_failures": 1,
    "stopped_alerts": 1,
    "rejected_proofs": 3,
    "backup_overdue": 1,
    "disk_low": 1,
}


def log_metrics(lines: Iterable[str]) -> dict[str, int]:
    counts = dict(
        requests=0,
        access_denials=0,
        rate_limited=0,
        verification_errors=0,
        server_errors=0,
        slow_requests=0,
    )
    for line in lines:
        match = REQUEST.search(line)
        if not match:
            continue
        endpoint, status, duration = match.groups()
        counts["requests"] += 1
        counts["access_denials"] += int(status in {"401", "403"})
        counts["rate_limited"] += int(status == "429")
        counts["verification_errors"] += int(endpoint == "verification" and int(status) >= 400)
        counts["server_errors"] += int(int(status) >= 500)
        counts["slow_requests"] += int(int(duration) >= 2000)
    return counts


async def collect(
    engine: AsyncEngine, storage: Path, verified_backup: Path, lines: Iterable[str]
) -> dict[str, int]:
    counts = log_metrics(lines)
    async with asyncio.timeout(10), engine.connect() as db:
        await db.execute(text("SET TRANSACTION READ ONLY"))
        row = (await db.execute(COUNTS)).mappings().one()
        counts.update({key: int(value) for key, value in row.items()})
    usage = shutil.disk_usage(storage)
    counts["disk_low"] = int(usage.free < max(1024**3, usage.total // 10))
    # Only the backup supervisor may write this marker, after remote verification.
    counts["backup_overdue"] = int(
        not verified_backup.is_file()
        or not 0 <= time.time() - verified_backup.stat().st_mtime <= 86400
    )
    return counts


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup-success", type=Path, required=True)
    args = parser.parse_args()
    try:
        settings = Settings()
        engine, _ = build_database(settings)
        try:
            metrics = await collect(engine, settings.storage_root, args.backup_success, sys.stdin)
        finally:
            await engine.dispose()
    except Exception:
        print(json.dumps({"alerts": ["operations_check_failed"]}))
        return 2
    alerts = [key for key, value in LIMITS.items() if metrics[key] >= value]
    print(json.dumps({"metrics": metrics, "alerts": alerts}, sort_keys=True))
    return int(bool(alerts))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
