"""Only these events have customer-facing text and authenticated navigation targets."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.business_models import AuditLog, NotificationOutbox

Category = Literal["quotations", "orders", "production", "support"]


@dataclass(frozen=True)
class Alert:
    title: str
    category: Category
    page: str
    owner: bool = False
    priority: bool = False

    def path(self, rid: UUID) -> str:
        if self.page == "inventory":
            return "/owner/inventory?low=true"
        return f"/{'owner' if self.owner else 'app'}/{self.page}/{rid}"


ALERTS = {
    "quotation.review": Alert("New request for review", "quotations", "quotations", True, True),
    "quotation.clarify": Alert(
        "The workshop needs a few details", "quotations", "quotations", priority=True
    ),
    "quotation.reject": Alert("The workshop declined your request", "quotations", "quotations"),
    "quotation.published": Alert("Your quotation is ready", "quotations", "quotations"),
    "quotation.reissued": Alert("Your revised quotation is ready", "quotations", "quotations"),
    "quotation.expired": Alert("Your quotation expired", "quotations", "quotations"),
    "quotation.superseded": Alert("Your quotation is being revised", "quotations", "quotations"),
    "quotation.accepted": Alert("Quotation accepted", "quotations", "quotations", True),
    "quotation.declined": Alert("Quotation declined", "quotations", "quotations", True),
    "quotation.reply": Alert(
        "Customer replied to your question", "quotations", "quotations", True, True
    ),
    "quotation.request_change": Alert(
        "Customer requested a change", "quotations", "quotations", True, True
    ),
    "design.scope": Alert(
        "Review your design scope", "quotations", "design-requests", priority=True
    ),
    "design.publish": Alert(
        "A design proof needs your review", "production", "design-requests", priority=True
    ),
    "design.feedback": Alert(
        "Customer reviewed a proof", "production", "design-requests", True, True
    ),
    "design.agreed": Alert("Design scope approved", "quotations", "quotations", True),
    "order.submit_evidence": Alert("Payment needs verification", "orders", "orders", True, True),
    "order.verify": Alert("Payment verified", "orders", "orders"),
    "order.reject": Alert("Payment proof needs attention", "orders", "orders", priority=True),
    "order.hold": Alert("Order placed on hold", "orders", "orders"),
    "order.settlement_held": Alert("Payment verified · Order on hold", "orders", "orders"),
    "order.resume": Alert("Order resumed", "orders", "orders"),
    "order.cancel": Alert("Order cancelled", "orders", "orders"),
    "order.request_refund": Alert("Refund pending", "orders", "orders"),
    "order.refund": Alert("Refund recorded", "orders", "orders"),
    "work.assignment": Alert("Paid order needs scheduling", "production", "jobs", True, True),
    "work.design": Alert("Paid design ready for work", "production", "design-requests", True, True),
    "work.hold": Alert("Order on hold · Review required", "orders", "orders", True, True),
    "work.scheduled": Alert("Print schedule confirmed", "production", "orders"),
    "work.low_stock": Alert(
        "Filament reached its reorder point", "production", "inventory", True, True
    ),
    "work.failure": Alert("Print failure · Review required", "production", "work", True, True),
    "work.inspection": Alert("Output ready for inspection", "production", "work", True, True),
    "work.shortfall": Alert("Outstanding units need a decision", "production", "work", True, True),
    "work.in_production": Alert("Printing in progress", "production", "orders"),
    "work.review_required": Alert("The workshop is reviewing your order", "production", "orders"),
    "work.ready_for_fulfillment": Alert("Quality checks passed", "production", "orders"),
    "work.ready_for_pickup": Alert("Ready for pickup", "production", "orders", priority=True),
    "work.shipped": Alert("Order shipped", "production", "orders"),
    "work.fulfilled": Alert("Handover confirmed", "production", "orders"),
    "work.completed": Alert("Print order completed", "production", "orders"),
    "work.download": Alert("Your approved model is ready", "production", "orders", priority=True),
    "work.designed": Alert("Manufacturing design completed", "production", "orders"),
    "support.question": Alert("Customer needs support", "support", "support", True, True),
    "support.answer": Alert("The workshop replied", "support", "support", priority=True),
    "support.closed": Alert("Support request resolved", "support", "support"),
    "support.done": Alert("Customer resolved a request", "support", "support", True),
}


def enqueue(db: AsyncSession, audit: AuditLog, customer: UUID) -> None:
    rule = ALERTS[audit.action]
    db.add(
        NotificationOutbox(
            audit_log_id=audit.id,
            recipient_user_id=None if rule.owner else customer,
            event_type=audit.action,
            payload_minimized={"request_id": str(audit.entity_id)},
        )
    )


async def notify(
    db: AsyncSession, rid: UUID, customer: UUID, actor: UUID | None, action: str, version: int
) -> None:
    audit = AuditLog(
        entity_id=rid,
        actor_user_id=actor,
        action=action,
        actor_kind="user" if actor else "system",
        system_actor=None if actor else "capacity-clock",
        metadata_snapshot={"version": version, "mode": "simulation"},
    )
    db.add(audit)
    await db.flush()
    enqueue(db, audit, customer)
