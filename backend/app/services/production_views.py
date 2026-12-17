"""Public progress contains no equipment, cost, inspection notes or internal decisions."""

from collections import Counter
from decimal import Decimal
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.production_schemas import JobView, WorkDetail, WorkEvent, WorkPage, WorkRow
from app.api.progress import Milestone, Phase, Progress
from app.database.business_models import ServiceRequest
from app.database.design_models import DesignProject, DesignScope, DesignVersion
from app.database.intake_models import RequestItem, UploadedFile
from app.database.inventory_models import Consumption
from app.database.models import User
from app.database.payment_models import Obligation, StageOrder
from app.database.production_models import (
    Delivery,
    DesignDelivery,
    Inspection,
    Job,
    JobUsage,
    Run,
    RunEvent,
)
from app.database.scheduling_models import Assignment
from app.services import attempts, design_delivery, planning, production, production_stock
from app.services.order_records import conflict
from app.services.quotations import clock


def label(row: ServiceRequest) -> str:
    return "Design" if row.stage_kind == "design" else "Print"


async def board(db: AsyncSession, user: User, limit: int, offset: int, closed: bool) -> WorkPage:
    assigned = (
        select(Assignment.id)
        .where(Assignment.order_id == StageOrder.id, Assignment.status == "approved")
        .exists()
    )
    rows = await db.execute(
        select(StageOrder, ServiceRequest, User.display_name, Run.phase, DesignProject.state)
        .join(ServiceRequest, ServiceRequest.id == StageOrder.id)
        .join(User, User.id == StageOrder.customer_id)
        .join(Obligation, Obligation.id == StageOrder.id)
        .outerjoin(Run, Run.order_id == StageOrder.id)
        .outerjoin(DesignProject, DesignProject.request_id == StageOrder.id)
        .where(
            StageOrder.mode == "simulation",
            StageOrder.status == "confirmed",
            Obligation.status == "paid",
            User.id != user.id,
            or_(Run.order_id.is_not(None), assigned, StageOrder.stage == "design"),
            Run.phase == "completed" if closed else Run.phase.is_distinct_from("completed"),
        )
        .order_by(StageOrder.updated_at, StageOrder.id)
        .limit(limit + 1)
        .offset(offset)
    )
    items = [
        WorkRow(
            order_id=o.id,
            customer=name,
            title=label(row),
            stage=o.stage,
            phase=phase
            or (
                "queued"
                if o.stage == "printing"
                else "design_approved"
                if state == "approved"
                else "design_review"
            ),
        )
        for o, row, name, phase, state in rows
    ]
    return WorkPage(items=items[:limit], more=len(items) > limit)


async def progress(db: AsyncSession, row: ServiceRequest, run: Run | None) -> Progress:
    rid = row.id
    # One timestamp per achieved stage. Internal notes and attempt identities stay private.
    milestones = (
        [
            Milestone(phase=cast(Phase, phase), recorded_at=at)
            for phase, at in await db.execute(
                select(RunEvent.phase, func.max(RunEvent.created_at))
                .where(RunEvent.order_id == rid)
                .group_by(RunEvent.phase)
                .order_by(func.max(RunEvent.version))
            )
        ]
        if run
        else []
    )
    if row.stage_kind == "design":
        version = await db.scalar(
            select(DesignVersion)
            .join(DesignProject, DesignProject.approved_version_id == DesignVersion.id)
            .where(DesignProject.request_id == rid)
        )
        file = await db.scalar(
            select(UploadedFile)
            .join(DesignDelivery, DesignDelivery.file_id == UploadedFile.id)
            .where(DesignDelivery.order_id == rid)
        )
        return Progress(
            milestones=milestones,
            phase="completed" if run else "design_approved" if version else "design_review",
            design_version=version.number if version else None,
            file_id=file.id if file else None,
            file_name=file.original_name if file else None,
        )
    total = await db.scalar(
        select(func.sum(RequestItem.quantity)).where(
            RequestItem.request_id == rid, RequestItem.active
        )
    )
    passed = await db.scalar(
        select(func.sum(Inspection.passed)).join(Job).where(Job.order_id == rid)
    )
    delivery = await db.get(Delivery, rid)
    return Progress(
        milestones=milestones,
        phase=cast(Phase, run.phase) if run else "queued",
        total=total or 0,
        passed=passed or 0,
        method=cast("Literal['pickup','delivery']", row.fulfillment_method),
        details=delivery.details if delivery else None,
    )


async def detail(db: AsyncSession, user: User, rid: UUID, offset: int) -> WorkDetail:
    stage, row, estimate = await production.paid(db, user, rid)
    customer = await db.get(User, row.customer_id)
    assert customer
    run = await db.get(Run, rid)
    events = (
        await db.scalars(
            select(RunEvent)
            .where(RunEvent.order_id == rid)
            .order_by(RunEvent.version.desc())
            .limit(21)
            .offset(offset)
        )
    ).all()
    result = WorkDetail(
        order_id=rid,
        title=label(row),
        customer=customer.display_name,
        progress=await progress(db, row, run),
        version=run.version if run else 0,
        jobs=[],
        notes=row.fulfillment_notes,
        events=[WorkEvent.model_validate(e, from_attributes=True) for e in events[:20]],
        more=len(events) > 20,
    )
    if row.stage_kind == "design":
        project = await db.scalar(select(DesignProject).where(DesignProject.request_id == rid))
        if project and project.approved_scope_id:
            result.design_id = project.id
            scope = await db.get(DesignScope, project.approved_scope_id)
            assert scope
            result.scope = scope.specification["deliverables"]
            result.digital = scope.specification["includes_digital_delivery"]
            data = await design_delivery.approved(db, rid)
            if data and not run:
                result.release_version = data[2].id
                result.release_name = data[3].original_name
        return result
    rows = await attempts.attempts(db, rid)
    if not rows:
        raise conflict("schedule_required", "Approve this print schedule before starting work.")
    items = {
        i.id: i.description or name
        for i, name in await db.execute(
            select(RequestItem, UploadedFile.original_name)
            .outerjoin(UploadedFile, UploadedFile.id == RequestItem.model_file_id)
            .where(RequestItem.request_id == rid)
        )
    }
    tasks = await planning.requirements(db, estimate.source_snapshot)
    numbers: Counter[UUID] = Counter()
    parents = {a.job.id: a.job.attempt_number for a in rows if a.job}
    retryable = attempts.retryable(rows)
    totals = {
        j: (g, w, c)
        for j, g, w, c in await db.execute(
            select(
                JobUsage.job_id,
                func.sum(Consumption.grams),
                func.sum(Consumption.wasted_grams),
                func.sum(JobUsage.cost_mmk),
            )
            .join(Consumption, Consumption.id == JobUsage.consumption_id)
            .join(Job, Job.id == JobUsage.job_id)
            .where(Job.order_id == rid)
            .group_by(JobUsage.job_id)
        )
    }
    now = await clock(db)
    for a in rows:
        item = a.hold.order_item_id
        numbers[item] += 1
        job, q = a.job, a.inspection
        grams = waste = cost = Decimal(0)
        if job and job.id in totals:
            grams, waste, cost = totals[job.id]
        elif not job and numbers[item] == 1:
            for use, spool in await production_stock.unlinked(db, rid, item):
                cost += production_stock.material_cost(spool, use.grams + use.wasted_grams)
                grams += use.grams
                waste += use.wasted_grams
        stocks = (
            await production_stock.stock(db, rid, item)
            if a.status in ("queued", "paused", "running")
            else []
        )
        proposal = await attempts.propose(db, a, tasks, estimate) if a in retryable else None
        result.jobs.append(
            JobView.model_validate(
                dict(
                    assignment_id=a.assignment.id,
                    job_id=job.id if job else None,
                    item=items[item] or "Item " + str(item)[:8],
                    printer=a.printer.display_name,
                    start=a.hold.window_start,
                    end=a.hold.window_end,
                    status=a.status,
                    attempt=job.attempt_number if job else numbers[item],
                    parent=parents.get(job.reprint_of_job_id)
                    if job and job.reprint_of_job_id
                    else None,
                    quantity=a.hold.quantity,
                    completed=job.completed if job else 0,
                    passed=q.passed if q else None,
                    rejected=q.rejected if q else 0,
                    rework=q.rework if q else 0,
                    grams=grams,
                    waste=waste,
                    cost=cost,
                    available=sum(r.remaining_grams for r, _ in stocks),
                    spools=[s.label for _, s in stocks],
                    retry=proposal[0] if proposal else None,
                    needs_retry=a in retryable,
                    can_start=attempts.valid(a, tasks, now),
                )
            )
        )
    return result
