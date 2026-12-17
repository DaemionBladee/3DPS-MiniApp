"""Bounded lists and permission-specific payment details."""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.order_schemas import History, OrderDetail, OrderRow, Orders, Status
from app.core.errors import AuthError
from app.database.business_models import AuditLog, ServiceRequest
from app.database.models import User
from app.database.payment_models import Attempt, Credit, Obligation, OrderEvent, Refund, StageOrder
from app.database.production_models import Run
from app.database.scheduling_models import Assignment
from app.services.orders import load
from app.services.production_views import progress
from app.services.quotation_views import requirements
from app.services.quotations import authorize, clock


def summary(o: StageOrder, p: Obligation, row: ServiceRequest, name: str) -> dict[str, Any]:
    items = requirements(row)
    return dict(
        order_id=o.id,
        version=o.version,
        mode=o.mode,
        stage=o.stage,
        status=o.status,
        category=p.category,
        customer=name,
        title=items[0].description[:100] if items else "Printing request",
        currency=p.currency,
        amount=p.amount,
        payment=p.status,
        due_at=p.due_at,
        updated_at=o.updated_at,
    )


async def queue(
    db: AsyncSession, user: User, owner: bool, status: Status | None, limit: int, offset: int
) -> Orders:
    authorize(user, owner)
    query = (
        select(StageOrder, Obligation, ServiceRequest, User.display_name)
        .select_from(StageOrder)
        .join(Obligation, Obligation.id == StageOrder.id)
        .join(ServiceRequest, ServiceRequest.id == StageOrder.id)
        .join(User, User.id == StageOrder.customer_id)
    )
    query = query.where(
        StageOrder.customer_id != user.id if owner else StageOrder.customer_id == user.id
    )
    if status:
        query = query.where(StageOrder.status == status)
    priority = "payment_under_review" if owner else "awaiting_payment"
    rows = (
        await db.execute(
            query.order_by(
                (StageOrder.status == priority).desc(), StageOrder.updated_at.desc(), StageOrder.id
            )
            .offset(offset)
            .limit(limit + 1)
        )
    ).all()
    return Orders(
        items=[OrderRow.model_validate(summary(*r)) for r in rows[:limit]],
        more=len(rows) > limit and offset + limit <= 10000,
    )


async def detail(db: AsyncSession, user: User, owner: bool, rid: UUID) -> OrderDetail:
    s = await load(db, rid, user, owner)
    o, p, a, h = s.order, s.due, s.attempt, s.hold
    row = await db.get(ServiceRequest, rid)
    customer = await db.get(User, o.customer_id)
    assert row and customer
    credit = await db.get(Credit, rid)
    refund = await db.get(Refund, rid)
    events = await db.execute(
        select(OrderEvent, AuditLog.reason)
        .join(AuditLog, OrderEvent.audit_id == AuditLog.id)
        .where(OrderEvent.order_id == rid)
        .order_by(OrderEvent.version.desc())
        .limit(50)
    )
    now = await clock(db)
    run = await db.get(Run, rid)
    state = None
    start = end = None
    if not run and o.stage == "printing" and o.status == "confirmed" and p.status == "paid":
        start, end = (
            await db.execute(
                select(
                    func.min(Assignment.planned_start_at), func.max(Assignment.planned_end_at)
                ).where(Assignment.order_id == rid, Assignment.status == "approved")
            )
        ).one()
        state = "queued" if start else "awaiting_assignment"
    return OrderDetail.model_validate(
        dict(
            **summary(o, p, row, customer.display_name),
            schedule_state=state,
            planned_start=start,
            planned_end=end,
            quotation_id=o.quotation_id,
            quote_version=s.quote.version,
            project_id=o.project_id,
            lines=s.quote.lines,
            notes=s.quote.notes,
            server_time=now,
            hold=("expired" if h.status == "held" and h.expires_at <= now else h.status)
            if h
            else None,
            hold_until=min(h.expires_at, p.due_at) if h and h.status == "held" else None,
            bank_account=s.account
            if s.assigned and (owner or "submit_evidence" in s.actions(False, now))
            else None,
            bank_configured=s.account is not None,
            has_receipt=bool(a and a.receipt_hash),
            settlement_reference=credit.transaction_key if owner and credit else None,
            credited_at=credit.recorded_at if credit else None,
            refunded_at=refund.processed_at if refund else None,
            history=[
                History(
                    version=e.version,
                    created_at=e.created_at,
                    action=e.action,
                    reason=reason
                    if owner or e.action in {"reject", "hold", "cancel", "request_refund"}
                    else None,
                )
                for e, reason in events
            ],
            progress=await progress(db, row, run)
            if (run or o.stage == "design") and o.status == "confirmed" and p.status == "paid"
            else None,
            actions=s.actions(owner, now, run),
        )
    )


async def receipt(
    db: AsyncSession, user: User, rid: UUID, *, owner: bool, version: int | None
) -> bytes | None:
    stage = await load(db, rid, user, owner)
    if version is not None and version != stage.order.version:
        raise AuthError(409, "order_changed", "Refresh this order to view its latest screenshot.")
    if not stage.attempt or not stage.attempt.receipt_hash:
        return None
    return await db.scalar(select(Attempt.receipt).where(Attempt.id == stage.attempt.id))
