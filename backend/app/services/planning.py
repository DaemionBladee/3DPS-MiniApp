"""Plan a complete order against shared calendars. A profile never adds machine time."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from math import isfinite
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.registry import safe_profile, snapshot
from app.database.analysis_models import SlicerProfile, VirtualPrinterModel
from app.database.scheduling_models import CapacityHold, VirtualPrinter
from app.pricing.policies import CapacityFixture


@dataclass(frozen=True)
class Task:
    item: UUID
    model: UUID
    profile: UUID
    material: str
    quantity: int
    seconds: int
    required_by: date | None = None


@dataclass(frozen=True)
class Slot:
    task: Task
    printer: UUID
    start: datetime
    quantity: int

    @property
    def end(self) -> datetime:
        return self.start + timedelta(seconds=self.task.seconds * self.quantity)


@dataclass
class Gap:
    printer: VirtualPrinter
    start: datetime
    end: datetime

    def fits(self, task: Task) -> bool:
        return (
            self.printer.status == "ready"
            and self.printer.printer_model_id == task.model
            and self.printer.material in {"both", task.material}
            and (
                not task.required_by
                or (self.start.astimezone(UTC) + timedelta(seconds=task.seconds)).date()
                <= task.required_by
            )
            and (self.end - self.start).total_seconds() >= task.seconds
        )


def compatible(item: dict[str, Any], profile: SlicerProfile, model: VirtualPrinterModel) -> bool:
    """Compare the exact accepted slice with the current registry and build envelope."""
    try:
        safe_profile(profile)
        spec = item["specification"]
        d = item["geometry"]["dimensions_mm"]
        caps = model.capabilities
        config = profile.configuration
        return bool(
            item["authoritative"]
            and item["geometry"]["build_volume_compatible"] is True
            and item["profile"] == snapshot(profile)
            and item["worker_image"] == profile.worker_image
            and item["executable_sha256"] == profile.executable_sha256
            and item["engine_version"] == profile.engine_version
            and model.id == profile.virtual_printer_model_id
            and model.simulation_only
            and profile.material_key == spec["material_key"]
            and profile.quality_key == spec["quality_key"]
            and profile.material_key.removeprefix("dev-").upper() in caps["materials"]
            and caps["nozzle_mm"] == config["nozzle_mm"]
            and all(
                isfinite(d[axis])
                and 0 < d[axis] <= min(config[f"build_{axis}_mm"], caps["build_mm"][i])
                for i, axis in enumerate("xyz")
            )
        )
    except (ValueError, TypeError, KeyError, IndexError, ArithmeticError):
        return False


async def requirements(db: AsyncSession, source: dict[str, Any]) -> list[Task]:
    tasks = []
    try:
        for item in source["items"]:
            if not item["profile"] or not item["metrics"]:
                return []
            profile = await db.get(
                SlicerProfile, UUID(item["profile"]["id"]), with_for_update={"read": True}
            )
            if not profile:
                return []
            model = await db.get(VirtualPrinterModel, profile.virtual_printer_model_id)
            if not model or not compatible(item, profile, model):
                return []
            qty = item["specification"]["quantity"]
            seconds = item["metrics"]["print_seconds"]
            if (
                type(qty) is not int
                or type(seconds) is not int
                or not 1 <= qty <= 1000
                or not 0 < seconds <= 604800
            ):
                return []
            deadline = item["specification"].get("required_by")
            tasks.append(
                Task(
                    UUID(item["item_id"]),
                    model.id,
                    profile.id,
                    profile.material_key,
                    qty,
                    seconds,
                    date.fromisoformat(deadline) if deadline else None,
                )
            )
    except (KeyError, ValueError, TypeError, AttributeError):
        return []
    return tasks


async def gaps(
    db: AsyncSession, now: datetime, earliest: datetime, exclude: UUID | None = None
) -> list[Gap]:
    printers = (
        await db.scalars(
            select(VirtualPrinter)
            .where(VirtualPrinter.status == "ready", VirtualPrinter.window_end > earliest)
            .order_by(VirtualPrinter.id)
        )
    ).all()
    taken: dict[UUID, list[CapacityHold]] = defaultdict(list)
    query = select(CapacityHold).where(
        CapacityHold.window_end > earliest,
        (CapacityHold.status == "confirmed")
        | ((CapacityHold.status == "held") & (CapacityHold.expires_at > now)),
    )
    if exclude:
        query = query.where(CapacityHold.order_id != exclude)
    for h in await db.scalars(query.order_by(CapacityHold.window_start)):
        taken[h.lane_id].append(h)
    result: list[Gap] = []
    for printer in printers:
        start = max(printer.window_start, earliest)
        for h in taken[printer.id]:
            if h.window_start > start:
                result.append(Gap(printer, start, h.window_start))
            start = max(start, h.window_end)
        if start < printer.window_end:
            result.append(Gap(printer, start, printer.window_end))
    return result


def plan(tasks: list[Task], free: list[Gap], only: UUID | None = None) -> list[Slot]:
    """Most constrained first, then earliest finish. Merge consecutive copies."""
    available = [Gap(g.printer, g.start, g.end) for g in free if not only or g.printer.id == only]
    result: list[Slot] = []
    for task in sorted(
        tasks,
        key=lambda t: (
            sum(g.fits(t) for g in available),
            t.required_by or date.max,
            -t.seconds,
            t.item,
        ),
    ):
        candidates = [g for g in available if g.fits(task)]
        allocated: dict[int, Slot] = {}
        for _ in range(task.quantity):
            chosen = min(
                (i for i, g in enumerate(candidates) if g.fits(task)),
                key=lambda i: (candidates[i].start, candidates[i].printer.id),
                default=None,
            )
            if chosen is None:
                return []
            gap = candidates[chosen]
            prev = allocated.get(chosen)
            allocated[chosen] = Slot(
                task,
                gap.printer.id,
                prev.start if prev else gap.start,
                prev.quantity + 1 if prev else 1,
            )
            gap.start += timedelta(seconds=task.seconds)
        result.extend(allocated.values())
    return sorted(result, key=lambda x: (x.start, x.printer))


async def estimate_capacity(
    db: AsyncSession, source: dict[str, Any], now: datetime
) -> list[CapacityFixture]:
    tasks = await requirements(db, source)
    if not tasks:
        return []
    # Eligibility is an all-items feasibility check, never additive profile budgets.
    free = await gaps(db, now, now + timedelta(minutes=15))
    fits = bool(plan(tasks, free))
    return [
        CapacityFixture(
            profile_id=str(pid),
            available_seconds=min(
                31536000, sum(t.quantity * t.seconds for t in tasks if t.profile == pid)
            )
            if fits
            else 0,
        )
        for pid in sorted({t.profile for t in tasks})
    ]
