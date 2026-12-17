"""All manual simulation decisions share one lock, version and audit boundary."""

from collections import Counter
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.production_schemas import (
    Advance,
    Dispatch,
    Inspect,
    Operate,
    Output,
    ReleaseDesign,
    Retry,
    WorkCommand,
    WorkResult,
)
from app.api.progress import Phase
from app.core.config import Settings
from app.database.business_models import ServiceRequest
from app.database.models import User
from app.database.payment_models import Credit
from app.database.pricing_models import PricingEstimate
from app.database.production_models import (
    Delivery,
    DesignDelivery,
    Inspection,
    JobUsage,
    Run,
    RunEvent,
)
from app.intake.storage import PrivateStorage
from app.pricing.configuration import configuration_lock
from app.services import alerts, attempts, design_delivery, planning, production_stock
from app.services.auth import Principal, require_owner
from app.services.order_records import conflict
from app.services.orders import Stage, load
from app.services.pricing import require_simulation
from app.services.quotations import clock
from app.services.requests import locked_request
from app.services.transactions import execute_command


async def paid(
    db: AsyncSession, user: User, rid: UUID
) -> tuple[Stage, ServiceRequest, PricingEstimate]:
    require_owner(user)
    row = await locked_request(db, user, rid, None)
    stage = await load(db, rid, user, True)
    estimate = await db.get(PricingEstimate, stage.quote.estimate_id)
    if (
        stage.order.status != "confirmed"
        or stage.due.status != "paid"
        or not await db.get(Credit, rid)
        or not stage.quote.approved_by
        or not estimate
        or row.status == "cancelled"
        or row.canonical_spec_sha256 != estimate.spec_sha256
        or row.revision != estimate.request_revision
    ):
        raise conflict("blocked", "Verify payment and the agreed specification before continuing.")
    return stage, row, estimate


def phase(rows: list[attempts.Attempt], target: dict[UUID, int]) -> Phase:
    passed: Counter[UUID] = Counter()
    for a in rows:
        if a.inspection:
            passed[a.hold.order_item_id] += a.inspection.passed
    if any(passed[k] > target[k] for k in passed):
        raise conflict()
    states = {a.status for a in rows}
    if "running" in states:
        return "in_production"
    if "paused" in states:
        return "paused"
    if "queued" in states:
        return "queued"
    if any(a.job and a.job.completed and not a.inspection for a in rows):
        return "quality_control"
    return "ready_for_fulfillment" if target and passed == target else "review_required"


async def perform(
    db: AsyncSession,
    user: User,
    stage: Stage,
    estimate: PricingEstimate,
    run: Run,
    b: Operate | Inspect | Output | Retry,
) -> UUID:
    rows = await attempts.attempts(db, run.order_id)
    now = await clock(db)
    tasks = await planning.requirements(db, estimate.source_snapshot)
    if run.version == 1:
        if not (
            isinstance(b, Operate)
            and b.action == "start"
            or isinstance(b, Output)
            and b.action == "cancel"
        ):
            raise conflict()
        if not stage.hold or stage.hold.status != "firm":
            raise conflict()
        await attempts.initialize(db, rows, tasks, now)
    a = next((r for r in rows if r.assignment.id == b.assignment_id), None)
    if not a or not a.job:
        raise conflict()
    job = a.job
    if isinstance(b, Operate):
        if b.action == "pause":
            if job.status != "running":
                raise conflict()
            job.status = "paused"
        else:
            if job.status != ("queued" if b.action == "start" else "paused") or not attempts.valid(
                a, tasks, now
            ):
                raise conflict(
                    "window_closed",
                    "Check the active profile and assigned window. Cancel expired work before rebooking.",
                )
            if not await production_stock.stock(
                db, run.order_id, job.item_id
            ) and not await db.scalar(
                select(JobUsage.job_id).where(JobUsage.job_id == job.id).limit(1)
            ):
                raise conflict("stock_required", "No reserved material remains for this attempt.")
            job.status = "running"
            job.started_at = job.started_at or now
    elif isinstance(b, Output):
        if b.action != "fail" and b.downtime_minutes is not None:
            raise conflict()
        if b.action == "cancel":
            if job.status not in ("paused", "queued") or b.completed:
                raise conflict()
        elif (
            job.status != "running"
            or b.completed > job.quantity
            or (b.action == "finish") != (b.completed == job.quantity)
        ):
            raise conflict(
                "invalid_output",
                "Finish all assigned units or report a failure with fewer completed copies.",
            )
        await production_stock.record(db, job, user.id, b)
        job.completed = b.completed
        job.ended_at = now
        job.status = {"fail": "failed", "finish": "completed", "cancel": "cancelled"}[b.action]
        await attempts.retire(db, a, user.id, b.reason)
    elif isinstance(b, Inspect):
        if (
            a.inspection
            or job.status not in ("completed", "failed")
            or not job.completed
            or b.passed + b.rejected + b.rework != job.completed
        ):
            raise conflict("invalid_qc", "Account for every completed unit exactly once.")
        a.inspection = Inspection(
            job_id=job.id,
            owner_id=user.id,
            passed=b.passed,
            rejected=b.rejected,
            rework=b.rework,
            reason=b.reason,
        )
        db.add(a.inspection)
    else:
        job = await attempts.reprint(db, stage.order, rows, a, tasks, estimate, user.id, b)
        rows = await attempts.attempts(db, run.order_id)
    target = {
        UUID(i["item_id"]): i["specification"]["quantity"]
        for i in estimate.source_snapshot["items"]
    }
    run.phase = phase(rows, target)
    return job.id


def fulfill(db: AsyncSession, row: ServiceRequest, run: Run, b: Dispatch | Advance) -> None:
    if isinstance(b, Dispatch) and run.phase == "preparing":
        db.add(Delivery(order_id=row.id, method=row.fulfillment_method, details=b.details))
        run.phase = "shipped" if row.fulfillment_method == "delivery" else "ready_for_pickup"
    elif b.action == "prepare" and run.phase == "ready_for_fulfillment":
        run.phase = "preparing"
    elif b.action == "handover" and run.phase in ("ready_for_pickup", "shipped"):
        run.phase = "fulfilled"
    elif b.action == "close" and run.phase == "fulfilled":
        run.phase = "completed"
    else:
        raise conflict(
            "invalid_handover", "Check inspection results and the current handover step."
        )


async def command(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    principal: Principal,
    key: str,
    rid: UUID,
    body: WorkCommand,
    storage: PrivateStorage,
) -> WorkResult:
    require_simulation(settings)

    async def authorize(db: AsyncSession, user: User) -> None:
        require_owner(user)
        await load(db, rid, user, True)

    async def apply(db: AsyncSession, user: User) -> WorkResult:
        await configuration_lock(db)
        stage, row, estimate = await paid(db, user, rid)
        run = await db.get(Run, rid, with_for_update=True)
        if body.version != (run.version if run else 0) or (run and run.phase == "completed"):
            raise conflict(
                "production_changed", "Refresh this order to review the latest decision."
            )
        previous_phase = run.phase if run else None
        if not run:
            run = Run(
                order_id=rid,
                version=1,
                phase="completed" if row.stage_kind == "design" else "in_production",
            )
            db.add(run)
            await db.flush()
        else:
            run.version += 1
        job_id = None
        if isinstance(body, ReleaseDesign):
            if row.stage_kind != "design":
                raise conflict()
            await design_delivery.release(db, row, body.design_version_id, storage)
        elif row.stage_kind != "printing":
            raise conflict()
        elif isinstance(body, (Dispatch, Advance)):
            fulfill(db, row, run, body)
        else:
            if run.phase not in (
                "queued",
                "paused",
                "in_production",
                "quality_control",
                "review_required",
            ):
                raise conflict()
            job_id = await perform(db, user, stage, estimate, run, body)
        db.add(
            RunEvent(
                order_id=rid,
                actor_id=user.id,
                version=run.version,
                phase=run.phase,
                action=body.action,
                downtime_minutes=body.downtime_minutes if isinstance(body, Output) else None,
                job_id=job_id,
                reason=body.reason,
            )
        )
        await db.flush()
        milestone = "work." + run.phase
        if isinstance(body, ReleaseDesign):
            milestone = "work.download" if await db.get(DesignDelivery, rid) else "work.designed"
        if previous_phase != run.phase and milestone in alerts.ALERTS:
            await alerts.notify(db, rid, row.customer_id, user.id, milestone, run.version)
        attention = None
        if body.action == "fail":
            attention = "work.failure"
        elif body.action == "finish":
            attention = "work.inspection"
        elif run.phase == "review_required":
            attention = "work.shortfall"
        if attention:
            await alerts.notify(db, rid, row.customer_id, user.id, attention, run.version)
        return WorkResult.model_validate(dict(version=run.version, phase=run.phase))

    try:
        return await execute_command(
            factory,
            settings,
            principal,
            "production." + str(rid),
            key,
            body.model_dump(mode="json"),
            WorkResult,
            apply,
            authorize,
        )
    except IntegrityError as error:
        if getattr(error.orig, "sqlstate", None) in {"23505", "23514", "23P01"}:
            raise conflict(
                "production_changed", "Refresh and check the order, material and schedule."
            ) from error
        raise
