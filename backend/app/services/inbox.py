"""Project only authorized, allowlisted outbox records. Read state is independent of delivery."""

from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.communication_schemas import (
    CommunicationResult,
    Failure,
    Failures,
    Inbox,
    Notice,
    Subscription,
)
from app.core.errors import AuthError
from app.database.business_models import AuditLog, ServiceRequest
from app.database.business_models import NotificationOutbox as Event
from app.database.communication_models import DeliveryLog, Preferences
from app.database.models import User
from app.services.alerts import ALERTS
from app.services.auth import require_owner
from app.services.order_records import conflict
from app.services.quotations import clock

OWNER_TYPES = [k for k, v in ALERTS.items() if v.owner]
CUSTOMER_TYPES = [k for k, v in ALERTS.items() if not v.owner]


def visible(user: User) -> Select[Event, UUID]:
    owner = user.role == "owner"
    return (
        select(Event, ServiceRequest.id)
        .join(AuditLog, AuditLog.id == Event.audit_log_id)
        .join(ServiceRequest, ServiceRequest.id == AuditLog.entity_id)
        .where(
            Event.event_type == AuditLog.action,
            Event.event_type.in_(OWNER_TYPES if owner else CUSTOMER_TYPES),
            Event.recipient_user_id.is_(None) if owner else Event.recipient_user_id == user.id,
            ServiceRequest.customer_id != user.id
            if owner
            else ServiceRequest.customer_id == user.id,
        )
    )


async def inbox(db: AsyncSession, user: User, offset: int, unread: bool) -> Inbox:
    query = visible(user)
    fresh = query.where(Event.read_at.is_(None))
    count = await db.scalar(select(func.count()).select_from(fresh.subquery()))
    rows = (
        await db.execute(
            (fresh if unread else query)
            .order_by(Event.created_at.desc(), Event.id.desc())
            .offset(offset)
            .limit(21)
        )
    ).all()
    prefs = await db.get(Preferences, (user.id, user.role))
    items = []
    for event, rid in rows[:20]:
        rule = ALERTS[event.event_type]
        items.append(
            Notice(
                id=event.id,
                title=rule.title,
                category=rule.category,
                priority=rule.priority,
                path=rule.path(rid),
                created_at=event.created_at,
                unread=event.read_at is None,
            )
        )
    return Inbox(
        items=items,
        more=len(rows) > 20,
        unread=count or 0,
        preferences=Subscription.model_validate(prefs, from_attributes=True)
        if prefs
        else Subscription(version=0, quotations=True, orders=True, production=True, support=True),
    )


async def mark_read(db: AsyncSession, user: User, identity: UUID) -> CommunicationResult:
    event = await db.scalar(visible(user).where(Event.id == identity).with_for_update(of=Event))
    if not event:
        raise AuthError(404, "missing_notification", "Notification not found.")
    if not event.read_at:
        event.read_at = await clock(db)
    return CommunicationResult(version=1)


async def subscribe(db: AsyncSession, user: User, b: Subscription) -> CommunicationResult:
    # execute_command locks the user row before the first preference insert.
    prefs = await db.get(Preferences, (user.id, user.role), with_for_update=True)
    if (prefs.version if prefs else 0) != b.version:
        raise conflict("preferences_changed", "Refresh to see your saved preferences.")
    if not prefs:
        prefs = Preferences(user_id=user.id, role=user.role)
        db.add(prefs)
    for field, value in b.model_dump(exclude={"version"}).items():
        setattr(prefs, field, value)
    prefs.version = b.version + 1
    return CommunicationResult(version=prefs.version)


async def failures(db: AsyncSession, user: User, offset: int) -> Failures:
    require_owner(user)
    base = (
        select(Event, AuditLog.correlation_id)
        .join(AuditLog, AuditLog.id == Event.audit_log_id)
        .where(
            Event.event_type.in_(list(ALERTS)),
            Event.last_error.is_not(None),
            Event.status.in_(("pending", "dead")),
        )
    )
    counts = dict(
        (
            await db.execute(
                base.with_only_columns(Event.status, func.count()).group_by(Event.status)
            )
        ).all()
    )
    rows = (
        await db.execute(
            base.order_by(Event.status, Event.created_at.desc(), Event.id).offset(offset).limit(21)
        )
    ).all()
    items = [
        Failure(
            id=e.id,
            title=ALERTS[e.event_type].title,
            recipient="owner" if ALERTS[e.event_type].owner else "customer",
            correlation_id=trace,
            attempts=e.attempts,
            error=e.last_error or "unknown",
            created_at=e.created_at,
            retry_at=e.next_attempt_at if e.status == "pending" else None,
        )
        for e, trace in rows[:20]
    ]
    return Failures(
        items=items,
        dead=counts.get("dead", 0),
        retrying=counts.get("pending", 0),
        more=len(rows) > 20,
    )


async def retry(db: AsyncSession, user: User, identity: UUID, attempts: int) -> CommunicationResult:
    require_owner(user)
    event = await db.get(Event, identity, with_for_update=True)
    if (
        not event
        or event.status != "dead"
        or event.attempts != attempts
        or event.event_type not in ALERTS
    ):
        raise conflict("delivery_changed", "This delivery is no longer waiting for review.")
    event.status = "pending"
    event.next_attempt_at = await clock(db)
    event.failures = 0
    event.last_error = None
    db.add(DeliveryLog(event_id=identity, actor_id=user.id, attempt=attempts, result="requeued"))
    return CommunicationResult(version=event.attempts)
