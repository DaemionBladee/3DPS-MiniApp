"""Exhaustive small-domain invariants for shared capacity and partial reprints."""

from datetime import UTC, datetime, timedelta
from itertools import product
from uuid import UUID, uuid4

from app.database.production_models import Inspection, Job
from app.database.scheduling_models import Assignment, CapacityHold, VirtualPrinter
from app.services.attempts import Attempt, retryable
from app.services.planning import Gap, Task, plan


def test_shared_capacity_never_leaks_partial_plans_or_overlapping_slots():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    model = uuid4()
    printers = [
        VirtualPrinter(id=UUID(int=i), printer_model_id=model, material="both", status="ready")
        for i in (1, 2)
    ]
    for a, b, x, y in product(range(5), range(5), range(1, 6), range(1, 6)):
        lanes = [
            Gap(printer, now, now + timedelta(minutes=minutes))
            for printer, minutes in zip(printers, (a, b), strict=True)
        ]
        tasks = [
            Task(uuid4(), model, uuid4(), material, quantity, 60)
            for material, quantity in (("dev-pla", x), ("dev-petg", y))
        ]
        slots = plan(tasks, lanes)
        # Each item has its own profile, but both consume the same two calendars.
        assert bool(slots) == (x + y <= a + b)
        assert plan(list(reversed(tasks)), list(reversed(lanes))) == slots
        if not slots:
            continue
        for task in tasks:
            assert sum(s.quantity for s in slots if s.task.item == task.item) == task.quantity
        for gap in lanes:
            cursor = now
            for slot in slots:
                if slot.printer == gap.printer.id:
                    assert cursor <= slot.start < slot.end <= gap.end
                    cursor = slot.end


def test_reprints_conserve_units_and_never_reopen_a_replaced_parent():
    for ordered in range(1, 9):
        for completed in range(ordered + 1):
            for passed in range(completed + 1):
                item = uuid4()
                job = Job(
                    id=uuid4(),
                    item_id=item,
                    quantity=ordered,
                    completed=completed,
                    status="completed" if completed == ordered else "failed",
                )
                initial = Attempt(
                    Assignment(), CapacityHold(order_item_id=item), VirtualPrinter(), job, None
                )
                if completed:
                    assert not retryable([initial])
                    initial.inspection = Inspection(
                        passed=passed, rejected=completed - passed, rework=0
                    )
                assert initial.missing + passed == ordered
                if passed == ordered:
                    assert not retryable([initial])
                    continue
                assert retryable([initial]) == [initial]
                for replacement_passed in range(initial.missing + 1):
                    replacement = Job(
                        id=uuid4(),
                        item_id=item,
                        quantity=initial.missing,
                        completed=initial.missing,
                        reprint_of_job_id=job.id,
                        status="completed",
                    )
                    child = Attempt(
                        Assignment(),
                        CapacityHold(order_item_id=item),
                        VirtualPrinter(),
                        replacement,
                        Inspection(
                            passed=replacement_passed,
                            rejected=0,
                            rework=initial.missing - replacement_passed,
                        ),
                    )
                    eligible = retryable([initial, child])
                    assert initial not in eligible
                    assert passed + replacement_passed + sum(a.missing for a in eligible) == ordered
