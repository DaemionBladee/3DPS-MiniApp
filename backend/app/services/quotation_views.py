"""Read models. Customers never select draft documents or private pricing projections."""

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import String, case, cast, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.api.pricing_schemas import OwnerEstimate
from app.api.quotation_schemas import (
    CustomerReview,
    Document,
    Entry,
    OwnerReview,
    PrivateDocument,
    Queue,
    QueueItem,
    Requirement,
)
from app.core.errors import AuthError
from app.database.business_models import AuditLog, ServiceRequest
from app.database.models import User
from app.database.payment_models import StageOrder
from app.database.pricing_models import PricingEstimate
from app.database.quotation_models import Quotation, QuotationReview
from app.services.pricing import project_estimate, stale_reasons
from app.services.quotations import authorize, clock, latest, usable
from app.services.requests import locked_request


def requirements(row: ServiceRequest) -> list[Requirement]:
    spec = row.submitted_spec or {}
    if row.stage_kind == "design":
        brief = spec.get("brief", {})
        return [
            Requirement(
                description=brief.get("description") or "Custom design",
                quantity=1,
                details=" · ".join(
                    str(brief[k])
                    for k in (
                        "intended_use",
                        "dimensions",
                        "units",
                        "tolerances",
                        "manufacturing_preferences",
                        "desired_completion_date",
                    )
                    if brief.get(k)
                ),
                special=brief.get("special_requirements", ""),
            )
        ]
    return [
        Requirement(
            description=s.get("description") or "3D print",
            quantity=s["quantity"],
            details=" · ".join(
                str(s[k]).removeprefix("dev-")
                for k in ("material_key", "color_key", "quality_key", "required_by")
                if s.get(k)
            ),
            special=s.get("special_requirements", ""),
        )
        for s in (i["specification"] for i in spec.get("items", []))
    ]


def item(row: ServiceRequest, name: str, state: str, doc: Quotation | None) -> QueueItem:
    items = requirements(row)
    title = items[0].description[:100] if items else "Printing request"
    if len(items) > 1:
        title += f" + {len(items) - 1} more"
    # Keep the last visible version for concurrency checks, even between offers.
    offer = (
        doc
        if state in {"draft", "issued", "expired", "accepted"}
        or (doc and doc.status == "test_declined")
        else None
    )
    return QueueItem.model_validate(
        dict(
            request_id=row.id,
            stage=row.stage_kind,
            service_type=row.service_type,
            submitted_at=row.submitted_at,
            customer=name,
            title=title,
            status=state,
            version=doc.version if doc else 0,
            total=offer.total if offer else None,
            currency_code=offer.currency_code if offer else None,
            expires_at=offer.expires_at if offer else None,
        )
    )


async def queue(
    db: AsyncSession,
    user: User,
    owner: bool,
    search: str,
    stage: str,
    status: str,
    sort: str,
    limit: int,
    offset: int,
) -> Queue:
    authorize(user, owner)
    now = await clock(db)
    last = (
        select(QuotationReview.status)
        .where(QuotationReview.request_id == ServiceRequest.id)
        .order_by(QuotationReview.sequence.desc())
        .limit(1)
        .lateral()
    )
    docs = select(Quotation).where(Quotation.request_id == ServiceRequest.id)
    if not owner:
        docs = docs.where(Quotation.issued_at.is_not(None))
    q = aliased(Quotation, docs.order_by(Quotation.version.desc()).limit(1).lateral())
    state = case(
        ((last.c.status == "issued") & (q.expires_at <= now), "expired"),
        (last.c.status == "draft", "draft" if owner else "pending_review"),
        else_=func.coalesce(last.c.status, "pending_review"),
    )
    query = (
        select(ServiceRequest, User.display_name, state, q)
        .select_from(ServiceRequest)
        .join(User, User.id == ServiceRequest.customer_id)
        .outerjoin(last, true())
        .outerjoin(q, true())
        .where(ServiceRequest.submitted_at.is_not(None))
    )
    if not owner:
        query = query.where(ServiceRequest.customer_id == user.id)
    if stage:
        query = query.where(ServiceRequest.stage_kind == stage)
    if search.strip():
        term = search.strip()
        # Match the references printed in the inbox and on every visible version.
        request_ref = term.removeprefix("#") or term
        quote_ref = term.lower().removeprefix("q-") or term
        query = query.where(
            or_(
                cast(ServiceRequest.id, String).icontains(request_ref, autoescape=True),
                docs.where(
                    cast(Quotation.id, String).icontains(quote_ref, autoescape=True)
                ).exists(),
                *(
                    column.icontains(term, autoescape=True)
                    for column in [
                        User.display_name,
                        User.username,
                        ServiceRequest.customer_notes,
                        ServiceRequest.submitted_spec["brief"]["description"].astext,
                        ServiceRequest.submitted_spec["items"][0]["specification"][
                            "description"
                        ].astext,
                    ]
                ),
            )
        )
    soon = (state == "issued") & (q.expires_at <= now + timedelta(minutes=15))
    groups = await db.execute(
        query.with_only_columns(state, func.count(), func.count().filter(soon)).group_by(state)
    )
    counts = {"soon": 0}
    for label, count, due in groups:
        counts[label] = count
        counts["soon"] += due
    if status:
        query = query.where(soon if status == "soon" else state == status)
    priority = (
        [
            "changes_requested",
            "pending_review",
            "draft",
            "expired",
            "issued",
            "clarification_requested",
        ]
        if owner
        else ["clarification_requested", "issued", "pending_review", "changes_requested"]
    )
    order = case({key: i for i, key in enumerate(priority)}, value=state, else_=10)
    if sort == "priority":
        query = query.order_by(order, q.expires_at.asc().nulls_last())
    elif sort == "expiry":
        query = query.order_by(case((state == "issued", q.expires_at)).asc().nulls_last())
    rows = (
        await db.execute(
            query.order_by(ServiceRequest.submitted_at.desc(), ServiceRequest.id)
            .offset(offset)
            .limit(limit + 1)
        )
    ).all()
    return Queue(
        items=[item(*r) for r in rows[:limit]],
        counts=counts,
        more=len(rows) > limit and offset + limit <= 10000,
    )


def document(doc: Quotation, e: PricingEstimate, now: datetime, owner: bool) -> Document:
    source = e.source_snapshot
    seconds = sum(
        i["metrics"]["print_seconds"] * i["specification"]["quantity"]
        for i in source.get("items", [])
        if i["metrics"]
    )
    status = (
        "test_expired"
        if doc.status == "test_issued" and doc.expires_at and doc.expires_at <= now
        else doc.status
    )
    values: dict[str, Any] = {
        key: getattr(doc, key)
        for key in (
            "id",
            "version",
            "mode",
            "currency_code",
            "total",
            "lines",
            "notes",
            "validity_minutes",
            "issued_at",
            "expires_at",
            "accepted_at",
            "rejected_at",
            "estimate_id",
        )
    }
    values.update(
        status=status,
        policy_version=source["policy"]["version"],
        print_seconds=seconds or None,
        deliverables=source.get("scope", {}).get("specification", {}).get("deliverables"),
    )
    return (
        PrivateDocument(**values, internal_notes=doc.internal_notes)
        if owner
        else Document(**values)
    )


async def detail(
    db: AsyncSession, user: User, owner: bool, rid: UUID
) -> CustomerReview | OwnerReview:
    authorize(user, owner)
    row = await locked_request(db, user, rid, None)
    if not row.submitted_at:
        raise AuthError(404, "review_missing", "No submitted request found.")
    customer = await db.get(User, row.customer_id)
    assert customer
    last = await latest(db, rid)
    state = last.status if last else "pending_review"
    sequence = last.sequence if last else 0
    query = (
        select(Quotation, PricingEstimate)
        .join(PricingEstimate, PricingEstimate.id == Quotation.estimate_id)
        .where(Quotation.request_id == rid)
    )
    if not owner:
        query = query.where(Quotation.issued_at.is_not(None))
        if state == "draft":
            state = "pending_review"
    docs = (await db.execute(query.order_by(Quotation.version.desc()))).all()
    now = await clock(db)
    current = docs[0][0] if docs else None
    if state == "issued" and current and current.expires_at and current.expires_at <= now:
        state = "expired"
        sequence += 1
    history = []
    events = await db.execute(
        select(QuotationReview, AuditLog)
        .join(AuditLog, AuditLog.id == QuotationReview.audit_id)
        .where(QuotationReview.request_id == rid)
        .order_by(QuotationReview.sequence.desc())
    )
    for review, event in events:
        if not owner and review.status == "draft":
            continue
        history.append(
            Entry(
                sequence=review.sequence,
                action=event.action.split(".")[-1],
                version=event.metadata_snapshot["version"],
                created_at=event.created_at,
                message=event.reason,
            )
        )
    data: dict[str, Any] = dict(
        item=item(row, customer.display_name, state, current),
        sequence=sequence,
        server_time=now,
        customer_notes=row.customer_notes,
        requirements=requirements(row),
        fulfillment=" · ".join(filter(None, [row.fulfillment_method, row.fulfillment_notes]))
        if row.stage_kind == "printing"
        else (row.submitted_spec or {}).get("brief", {}).get("delivery_kind", ""),
        documents=[document(d, e, now, owner) for d, e in docs],
        history=history,
        order_exists=state == "accepted" and (await db.get(StageOrder, rid)) is not None,
        can_accept=state == "issued"
        and bool(docs)
        and not await stale_reasons(db, row, docs[0][1]),
    )
    if not owner:
        return CustomerReview(**data)
    e = await db.scalar(
        select(PricingEstimate)
        .where(PricingEstimate.request_id == rid)
        .order_by(PricingEstimate.number.desc())
        .limit(1)
    )
    estimate = await project_estimate(db, row, e, private=True) if e else None
    assert estimate is None or isinstance(estimate, OwnerEstimate)
    return OwnerReview(
        **data,
        username=customer.username,
        revision=row.revision,
        spec_sha256=row.canonical_spec_sha256,
        estimate=estimate,
        can_prepare=bool(e and estimate and estimate.current and usable(e)),
    )
