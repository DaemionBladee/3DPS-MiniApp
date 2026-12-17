"""One private conversation per submitted stage. Route identifiers convey no access."""

from typing import Literal
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.communication_schemas import (
    CommunicationResult,
    Conversation,
    Reply,
    SupportEntry,
    Topic,
    Topics,
)
from app.core.errors import AuthError
from app.database.business_models import ServiceRequest
from app.database.communication_models import Message, Thread
from app.database.models import User
from app.database.payment_models import StageOrder
from app.services.alerts import notify
from app.services.order_records import conflict
from app.services.quotations import clock

Filter = Literal["open", "waiting", "resolved", "new"]


def accessible(user: User) -> Select[ServiceRequest, Thread, str, UUID]:
    owner = user.role == "owner"
    return (
        select(ServiceRequest, Thread, User.display_name, StageOrder.id)
        .join(User, User.id == ServiceRequest.customer_id)
        .outerjoin(Thread, Thread.request_id == ServiceRequest.id)
        .outerjoin(StageOrder, StageOrder.id == ServiceRequest.id)
        .where(
            ServiceRequest.customer_id != user.id
            if owner
            else ServiceRequest.customer_id == user.id,
            ServiceRequest.submitted_at.is_not(None),
            ServiceRequest.mode == "simulation",
        )
    )


def topic(
    row: ServiceRequest, thread: Thread | None, name: str, order: UUID | None, user: User
) -> Topic:
    owner = user.role == "owner"
    page = "orders" if order else "design-requests" if row.stage_kind == "design" else "requests"
    return Topic.model_validate(
        dict(
            id=row.id,
            stage=row.stage_kind,
            customer=name if owner else None,
            state=thread.state if thread else "new",
            version=thread.version if thread else 0,
            updated_at=thread.updated_at if thread else row.created_at,
            path=f"/{'owner' if owner else 'app'}/{page}/{row.id}",
        )
    )


async def topics(db: AsyncSession, user: User, view: Filter, offset: int) -> Topics:
    condition = {
        "new": Thread.request_id.is_(None),
        "waiting": Thread.state == user.role,
        "open": Thread.state.in_(("owner", "customer")),
        "resolved": Thread.state == "resolved",
    }[view]
    rows = (
        await db.execute(
            accessible(user)
            .where(condition)
            .order_by(
                func.coalesce(Thread.updated_at, ServiceRequest.created_at).desc(),
                ServiceRequest.id,
            )
            .offset(offset)
            .limit(21)
        )
    ).all()
    return Topics(items=[topic(*r, user) for r in rows[:20]], more=len(rows) > 20)


def missing() -> AuthError:
    return AuthError(404, "missing_thread", "This support conversation is unavailable.")


async def conversation(db: AsyncSession, user: User, rid: UUID, before: int | None) -> Conversation:
    data = (await db.execute(accessible(user).where(ServiceRequest.id == rid))).one_or_none()
    if not data:
        raise missing()
    info = topic(*data, user)
    query = select(Message).where(Message.request_id == rid, Message.sequence <= info.version)
    if before is not None:
        query = query.where(Message.sequence < before)
    rows = (await db.scalars(query.order_by(Message.sequence.desc()).limit(31))).all()
    return Conversation(
        topic=info,
        messages=[
            SupportEntry.model_validate(r, from_attributes=True) for r in reversed(rows[:30])
        ],
        older=len(rows) > 30,
    )


async def reply(db: AsyncSession, user: User, rid: UUID, b: Reply) -> CommunicationResult:
    row = await db.scalar(
        accessible(user).where(ServiceRequest.id == rid).with_for_update(of=ServiceRequest)
    )
    if not row:
        raise missing()
    thread = await db.get(Thread, rid, with_for_update=True)
    close = b.action == "resolve"
    if b.version != (thread.version if thread else 0) or (
        close and (not thread or thread.state == "resolved")
    ):
        raise conflict("conversation_changed", "Read the latest messages before continuing.")
    timestamp = await clock(db)
    if not thread:
        thread = Thread(request_id=rid)
        db.add(thread)
    owner = user.role == "owner"
    thread.version = b.version + 1
    thread.updated_at = timestamp
    thread.state = "resolved" if close else "customer" if owner else "owner"
    await db.flush()
    db.add(
        Message(
            request_id=rid,
            sequence=thread.version,
            body=b.message,
            author_id=user.id,
            author_role=user.role,
            resolved=close,
            created_at=thread.updated_at,
        )
    )
    action = ("closed" if owner else "done") if close else ("answer" if owner else "question")
    await notify(db, rid, row.customer_id, user.id, "support." + action, thread.version)
    return CommunicationResult(version=thread.version)
