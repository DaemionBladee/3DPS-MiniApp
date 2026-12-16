"""All quotation writers serialize on the submitted stage, then guard the journal position."""

from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.quotation_schemas import (
    Accept,
    Answer,
    CustomerCommand,
    Decline,
    EditDraft,
    OwnerCommand,
    Proceed,
    Publish,
    Receipt,
    ReviewDecision,
    State,
)
from app.core.config import Settings
from app.core.errors import AuthError
from app.database.business_models import AuditLog, NotificationOutbox, ServiceRequest
from app.database.models import User
from app.database.pricing_models import PricingEstimate, PricingEstimateLine
from app.database.quotation_models import Quotation, QuotationReview
from app.pricing.configuration import configuration_lock
from app.pricing.engine import MAX_TOTAL
from app.services.auth import Principal, require_owner
from app.services.order_records import materialize
from app.services.pricing import require_simulation, stale_reasons
from app.services.requests import locked_request
from app.services.transactions import execute_command

OWNER_ALERTS = {"accepted", "declined", "reply", "request_change", "review"}
CUSTOMER_ALERTS = {"clarify", "reject", "published", "reissued", "expired", "superseded"}


def authorize(user: User, owner: bool) -> None:
    if owner:
        require_owner(user)
    elif user.role != "customer":
        raise AuthError(403, "customer_required", "Only the customer may respond.")


def conflict() -> AuthError:
    return AuthError(409, "quotation_changed", "Refresh and review the current quotation.")


async def clock(db: AsyncSession) -> datetime:
    now: datetime = (await db.execute(select(func.clock_timestamp()))).scalar_one()
    return now


async def latest(db: AsyncSession, rid: UUID) -> QuotationReview | None:
    return await db.scalar(
        select(QuotationReview)
        .where(QuotationReview.request_id == rid)
        .order_by(QuotationReview.sequence.desc())
        .limit(1)
    )


def usable(e: PricingEstimate) -> bool:
    return bool(
        e.currency_code == "MMK"
        and e.total
        and e.total > 0
        and e.eligibility_decision != "error"
        and (e.stage_kind != "design" or e.source_snapshot["scope"]["agreed_at"])
    )


async def basis(db: AsyncSession, row: ServiceRequest, identity: UUID) -> PricingEstimate:
    e = await db.get(PricingEstimate, identity)
    if not e or e.request_id != row.id or not usable(e) or await stale_reasons(db, row, e):
        raise AuthError(
            409, "estimate_changed", "Review a current, complete estimate before proceeding."
        )
    return e


async def record(
    db: AsyncSession,
    row: ServiceRequest,
    user: User | None,
    action: str,
    sequence: int,
    status: State,
    doc: Quotation | None,
    message: str | None = None,
    *,
    journal: bool = True,
) -> Receipt:
    event = "quotation." + action
    audit = AuditLog(
        actor_user_id=user.id if user else None,
        actor_kind="user" if user else "system",
        system_actor=None if user else "quotation-clock",
        entity_id=row.id,
        action=event,
        reason=message,
        metadata_snapshot={
            "quotation_id": str(doc.id) if doc else None,
            "version": doc.version if doc else 0,
            "sequence": sequence,
            "status": status,
            "mode": "simulation_offer",
            "revision": row.revision,
            "spec_sha256": row.canonical_spec_sha256,
            "estimate_id": str(doc.estimate_id) if doc else None,
        },
    )
    db.add(audit)
    await db.flush()
    if journal:
        db.add(
            QuotationReview(
                request_id=row.id,
                sequence=sequence,
                status=status,
                quotation_id=doc.id if doc else None,
                audit_id=audit.id,
            )
        )
    if action in OWNER_ALERTS | CUSTOMER_ALERTS:
        db.add(
            NotificationOutbox(
                audit_log_id=audit.id,
                event_type=event,
                recipient_user_id=None if action in OWNER_ALERTS else row.customer_id,
                payload_minimized={"request_id": str(row.id), "version": doc.version if doc else 0},
            )
        )
    await db.flush()
    return Receipt(sequence=sequence, status=status)


async def expire(db: AsyncSession, row: ServiceRequest, doc: Quotation, sequence: int) -> None:
    doc.updated_at = await clock(db)
    doc.status = "test_expired"
    await record(db, row, None, "expired", sequence, "expired", doc)


async def expire_one(db: AsyncSession) -> bool:
    row = await db.scalar(
        select(ServiceRequest)
        .join(Quotation, Quotation.request_id == ServiceRequest.id)
        .where(Quotation.status == "test_issued", Quotation.expires_at <= func.clock_timestamp())
        .order_by(Quotation.expires_at)
        .limit(1)
        .with_for_update(of=ServiceRequest, skip_locked=True)
    )
    if not row:
        return False
    review = await latest(db, row.id)
    assert review and review.quotation_id
    doc = await db.get(Quotation, review.quotation_id)
    if not doc or doc.status != "test_issued":
        return False
    await expire(db, row, doc, review.sequence + 1)
    return True


def line(label: str, qty: int, price: Decimal) -> dict[str, str | int]:
    return {
        "description": label,
        "quantity": qty,
        "unit_price": format(price, "f"),
        "subtotal": format(price * qty, "f"),
    }


async def prepare(
    db: AsyncSession, row: ServiceRequest, e: PricingEstimate, version: int
) -> Quotation:
    assert e.total
    shipping = await db.scalar(
        select(PricingEstimateLine.amount).where(
            PricingEstimateLine.estimate_id == e.id,
            PricingEstimateLine.component_code == "shipping",
        )
    ) or Decimal(0)
    label = (
        "Custom design · agreed scope"
        if row.stage_kind == "design"
        else "3D printing · complete batch"
    )
    lines = [line(label, 1, e.total)]
    if 0 < shipping < e.total:
        lines = [line(label, 1, e.total - shipping), line("Delivery", 1, shipping)]
    doc = Quotation(
        request_id=row.id,
        customer_id=row.customer_id,
        version=version,
        estimate_id=e.id,
        currency_code=e.currency_code,
        status="draft",
        total=e.total,
        lines=lines,
        notes="",
        internal_notes="",
        validity_minutes=30,
    )
    db.add(doc)
    await db.flush()
    return doc


def edit(doc: Quotation, e: PricingEstimate, body: EditDraft) -> None:
    total = sum((i.unit_price * i.quantity for i in body.lines), Decimal(0))
    if (
        any(
            i.unit_price <= 0 or (e.currency_code == "XTR" and i.unit_price % 1) for i in body.lines
        )
        or total > MAX_TOTAL
        or total % Decimal(e.policy_snapshot["rounding_step"])
    ):
        raise AuthError(422, "invalid_total", "Check units and the policy rounding increment.")
    if total != e.total and not body.internal_notes:
        raise AuthError(422, "adjustment_reason", "Record the reason for the adjusted total.")
    doc.estimate_id = e.id
    doc.total = total
    doc.lines = [line(i.description, i.quantity, i.unit_price) for i in body.lines]
    doc.notes = body.notes
    doc.internal_notes = body.internal_notes
    doc.validity_minutes = body.validity_minutes


async def decide(
    db: AsyncSession, row: ServiceRequest, user: User, body: OwnerCommand | CustomerCommand
) -> Receipt:
    last = await latest(db, row.id)
    seq = last.sequence if last else 0
    state = last.status if last else "pending_review"
    doc = await db.scalar(
        select(Quotation)
        .where(Quotation.request_id == row.id)
        .order_by(Quotation.version.desc())
        .limit(1)
    )
    version = doc.version if doc else 0
    if doc and doc.status == "test_issued" and doc.expires_at and doc.expires_at <= await clock(db):
        if not isinstance(body, (Proceed, ReviewDecision)):
            raise AuthError(409, "quotation_expired", "This quotation has expired.")
        await expire(db, row, doc, seq + 1)
        state = "expired"
        # A read can derive expiry before the background sweep appends the journal entry.
        seq += 1
    if body.sequence != seq or body.version != version:
        raise conflict()
    seq += 1
    reviewable = state in {"pending_review", "changes_requested", "expired"}
    if isinstance(body, ReviewDecision) and reviewable:
        return await record(
            db,
            row,
            user,
            body.action,
            seq,
            "rejected" if body.action == "reject" else "clarification_requested",
            None,
            body.message,
        )
    if isinstance(body, Answer) and body.action == "reply" and state == "clarification_requested":
        return await record(db, row, user, "reply", seq, "pending_review", None, body.message)
    if isinstance(body, Proceed) and (
        (reviewable and body.action == "approve") or (state == "issued" and body.action == "revise")
    ):
        e = await basis(db, row, body.estimate_id)
        if state == "issued" and doc:
            doc.updated_at = await clock(db)
            doc.status = "test_superseded"
            await record(db, row, user, "superseded", seq, "draft", doc, journal=False)
        draft = await prepare(db, row, e, version + 1)
        await record(db, row, user, "approved", seq, "draft", draft, journal=False)
        return await record(db, row, user, "created", seq, "draft", draft)
    if not doc:
        raise conflict()
    if state == "draft":
        if isinstance(body, EditDraft):
            edit(doc, await basis(db, row, body.estimate_id), body)
            doc.updated_at = await clock(db)
            return await record(db, row, user, "updated", seq, "draft", doc)
        if isinstance(body, Publish):
            e = await basis(db, row, doc.estimate_id)
            now = await clock(db)
            doc.status = "test_issued"
            doc.approved_by = user.id
            doc.updated_at = doc.issued_at = now
            doc.expires_at = min(
                now + timedelta(minutes=doc.validity_minutes),
                e.expires_at,
                now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1),
            )
            if doc.expires_at <= now:
                raise conflict()
            return await record(
                db, row, user, "published" if version == 1 else "reissued", seq, "issued", doc
            )
    if state == "issued" and doc.status == "test_issued":
        if isinstance(body, Accept):
            await basis(db, row, doc.estimate_id)
        now = await clock(db)
        if not doc.expires_at or now >= doc.expires_at:
            raise conflict()
        doc.updated_at = now
        if isinstance(body, Accept):
            doc.status = "test_accepted"
            doc.accepted_at = now
            await materialize(db, row, doc, user)
            return await record(db, row, user, "accepted", seq, "accepted", doc)
        if isinstance(body, Decline):
            doc.status = "test_declined"
            doc.rejected_at = now
            return await record(db, row, user, "declined", seq, "rejected", doc, body.message)
        if isinstance(body, Answer) and body.action == "request_change":
            doc.status = "test_superseded"
            await record(db, row, user, "superseded", seq, "changes_requested", doc, journal=False)
            return await record(
                db, row, user, "request_change", seq, "changes_requested", doc, body.message
            )
    raise conflict()


async def command(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    principal: Principal,
    key: str,
    rid: UUID,
    body: OwnerCommand | CustomerCommand,
    *,
    owner: bool,
) -> Receipt:
    if owner != isinstance(body, (Proceed, ReviewDecision, Publish, EditDraft)):
        raise AuthError(403, "wrong_workflow", "This action is unavailable.")

    async def replay(db: AsyncSession, user: User) -> None:
        authorize(user, owner)
        row = await locked_request(db, user, rid, None)
        if owner and row.customer_id == user.id:
            raise AuthError(403, "self_review", "You cannot review your own request.")

    async def operation(db: AsyncSession, user: User) -> Receipt:
        require_simulation(settings)
        authorize(user, owner)
        await configuration_lock(db)
        row = await locked_request(db, user, rid, None)
        if owner and row.customer_id == user.id:
            raise AuthError(403, "self_review", "You cannot review your own request.")
        if not row.submitted_at or row.mode != "simulation":
            raise conflict()
        return await decide(db, row, user, body)

    return await execute_command(
        factory,
        settings,
        principal,
        f"quotation.{'owner' if owner else 'customer'}:{rid}",
        key,
        body.model_dump(mode="json"),
        Receipt,
        operation,
        replay,
    )
