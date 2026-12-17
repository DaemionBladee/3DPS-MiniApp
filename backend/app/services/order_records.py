"""Stage identity and journaling shared by acceptance and checkout."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AuthError
from app.database.business_models import AuditLog, ServiceRequest
from app.database.models import User
from app.database.payment_models import Attempt, Obligation, OrderEvent, StageOrder
from app.database.quotation_models import Quotation
from app.services import alerts


def conflict(
    code: str = "order_changed", message: str = "Refresh the order before continuing."
) -> AuthError:
    return AuthError(409, code, message)


async def log(
    db: AsyncSession,
    order: StageOrder,
    user: User,
    action: str,
    reason: str | None = None,
    attempt: Attempt | None = None,
) -> None:
    order.version += 1
    order.updated_at = datetime.now(UTC)
    audit = AuditLog(
        actor_user_id=user.id,
        entity_id=order.id,
        action="order." + action,
        reason=reason,
        metadata_snapshot={
            "order_id": str(order.id),
            "quotation_id": str(order.quotation_id),
            "status": order.status,
            "version": order.version,
            "mode": "simulation",
            "stage": order.stage,
        },
    )
    db.add(audit)
    await db.flush()
    if audit.action in alerts.ALERTS:
        alerts.enqueue(db, audit, order.customer_id)
    if action in ("verify", "settlement_held", "hold"):
        follow_up = (
            "work.hold"
            if action != "verify"
            else "work.assignment"
            if order.stage == "printing"
            else "work.design"
        )
        await alerts.notify(db, order.id, order.customer_id, user.id, follow_up, order.version)
    db.add(
        OrderEvent(
            order_id=order.id,
            version=order.version,
            audit_id=audit.id,
            attempt_id=attempt.id if attempt else None,
            action=action,
            status=order.status,
        )
    )
    await db.flush()


async def materialize(
    db: AsyncSession, row: ServiceRequest, q: Quotation, user: User
) -> StageOrder:
    if (
        row.mode != "simulation"
        or q.mode != "simulation_offer"
        or q.status != "test_accepted"
        or not q.expires_at
        or q.request_id != row.id
        or q.customer_id != user.id
        or row.customer_id != user.id
        or q.currency_code != "MMK"
    ):
        raise conflict()
    order = StageOrder(
        id=row.id,
        customer_id=row.customer_id,
        project_id=row.service_project_id,
        stage=row.stage_kind,
        quotation_id=q.id,
        status="awaiting_payment",
        version=0,
    )
    db.add(order)
    await log(db, order, user, "created")
    db.add(
        Obligation(
            id=row.id,
            amount=q.total,
            currency=q.currency_code,
            category="digital_goods" if row.stage_kind == "design" else "physical_goods",
            status="unpaid",
            due_at=q.expires_at,
        )
    )
    return order


def design_released(order: StageOrder | None) -> bool:
    return bool(
        order and order.stage == "design" and order.status == "confirmed" and order.released_by
    )
