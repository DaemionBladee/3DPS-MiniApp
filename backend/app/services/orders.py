"""Versioned stage commands. The UI and writes share the same action guards."""

import asyncio
import base64
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from PIL import Image
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.order_schemas import (
    AccountDetails,
    CompleteRefund,
    CustomerAction,
    Evidence,
    OwnerAction,
    Result,
    Start,
    VerifyTransfer,
)
from app.core.config import Settings
from app.core.errors import AuthError
from app.database.business_models import ServiceRequest
from app.database.design_models import DesignProject
from app.database.models import User
from app.database.payment_models import (
    Attempt,
    BankAccount,
    Credit,
    MockHold,
    Obligation,
    OrderBankAccount,
    Refund,
    StageOrder,
)
from app.database.pricing_models import PricingEstimate
from app.database.production_models import Run
from app.database.quotation_models import Quotation
from app.pricing.configuration import configuration_lock
from app.services import bank_accounts, capacity, simulation_holds
from app.services.auth import Principal
from app.services.order_records import conflict, log, materialize
from app.services.pricing import require_simulation
from app.services.quotations import authorize, basis, clock
from app.services.requests import locked_request
from app.services.reservations import release_stock
from app.services.transactions import execute_command


def normalized(value: str) -> str:
    result = re.sub("[ -]", "", value).upper()
    if len(result) < 6:
        raise AuthError(422, "invalid_reference", "Enter at least six letters or digits.")
    return result


def sanitize_receipt(encoded: str) -> bytes:
    try:
        raw = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG"]) as image:
            if (
                len(raw) > 524288
                or image.width * image.height > 4000000
                or getattr(image, "is_animated", False)
            ):
                raise ValueError
            output = io.BytesIO()
            image.convert("RGB").save(output, format="JPEG", quality=85)
            if output.tell() > 524288:
                raise ValueError
            return output.getvalue()
    except (
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        SyntaxError,
    ) as error:
        raise AuthError(
            422, "invalid_receipt", "Use a smaller PNG or JPEG test receipt."
        ) from error


@dataclass
class Stage:
    order: StageOrder
    due: Obligation
    quote: Quotation
    attempt: Attempt | None
    hold: MockHold | None
    account: AccountDetails | None
    assigned: bool

    def actions(self, owner: bool, now: datetime, run: Run | None = None) -> list[str]:
        # Only a fully stopped, unresolved print can return to the refund workflow.
        if run:
            if not owner or run.phase != "review_required":
                return []
            return {"confirmed": ["request_refund"], "refund_pending": ["refund"]}.get(
                self.order.status, []
            )
        o, p, a, h = self.order, self.due, self.attempt, self.hold
        if p.currency != "MMK":
            return []
        if not owner:
            if (
                o.status != "awaiting_payment"
                or p.status != "unpaid"
                or p.due_at <= now
                or not self.account
            ):
                return []
            if not self.assigned or (
                o.stage == "printing" and not (h and h.status == "held" and h.expires_at > now)
            ):
                return ["checkout"]
            return ["submit_evidence"]
        if o.status == "refund_pending":
            return ["refund"]
        if o.status in {"refunded", "cancelled"}:
            return []
        if o.status == "on_hold":
            if p.status == "paid":
                return ["resume", "request_refund"]
            return ["resume", "cancel"] if p.status == "unpaid" else ["resume"]
        if o.status == "confirmed":
            return ["hold", "request_refund"]
        if o.status == "payment_under_review":
            can_verify = self.assigned and a and a.receipt_hash and p.status == "under_review"
            return ["verify", "reject", "hold"] if can_verify else ["reject", "hold"]
        return ["hold", "cancel"]


async def load(db: AsyncSession, rid: UUID, user: User, owner: bool) -> Stage:
    authorize(user, owner)
    order = await db.scalar(select(StageOrder).where(StageOrder.id == rid).with_for_update())
    if not order or (not owner and order.customer_id != user.id):
        raise AuthError(404, "order_missing", "Order unavailable.")
    if owner and order.customer_id == user.id:
        raise AuthError(403, "self_review", "You cannot review your own payment.")
    due = await db.get(Obligation, rid)
    q = await db.get(Quotation, order.quotation_id)
    if (
        not due
        or not q
        or q.status != "test_accepted"
        or order.mode != "simulation"
        or due.mode != "simulation"
    ):
        raise conflict()
    attempt = await db.scalar(
        select(Attempt)
        .where(Attempt.obligation_id == rid)
        .order_by(Attempt.submitted_at.desc(), Attempt.id)
        .limit(1)
    )
    account: AccountDetails | None
    assignment = await db.get(OrderBankAccount, rid)
    if assignment:
        account = AccountDetails.model_validate(
            await db.get(BankAccount, assignment.account_version), from_attributes=True
        )
    else:
        account = await bank_accounts.latest(db) if due.currency == "MMK" else None
    return Stage(
        order, due, q, attempt, await db.get(MockHold, rid), account, assignment is not None
    )


async def checkout(
    db: AsyncSession, row: ServiceRequest, s: Stage, body: CustomerAction
) -> Attempt | None:
    o, p, q = s.order, s.due, s.quote
    estimate = await basis(db, row, q.estimate_id)
    now = await clock(db)
    if (
        p.due_at <= now
        or row.status == "cancelled"
        or (isinstance(body, Start) and body.quotation_id != q.id)
    ):
        raise conflict()
    if not s.account or p.currency != "MMK":
        raise conflict()
    if o.stage == "printing" and not await simulation_holds.available(
        db, o, estimate, now, reserve=body.action == "checkout", deadline=p.due_at
    ):
        raise conflict(
            "hold_unavailable",
            "Filament or compatible printer time is unavailable. Ask the workshop to review it.",
        )
    if isinstance(body, Start):
        if not s.assigned:
            db.add(OrderBankAccount(order_id=o.id, account_version=s.account.version))
        return None
    if not s.assigned:
        raise conflict()
    receipt = await asyncio.to_thread(sanitize_receipt, body.receipt_base64)
    now = await clock(db)
    if p.due_at <= now or (o.stage == "printing" and (not s.hold or s.hold.expires_at <= now)):
        raise conflict("expired_hold", "Refresh the reservation before submitting proof.")
    attempt = Attempt(
        obligation_id=o.id,
        method="mock_transfer",
        status="pending_verification",
        receipt=receipt,
        receipt_hash=hashlib.sha256(receipt).hexdigest(),
    )
    db.add(attempt)
    o.status = "payment_under_review"
    p.status = "under_review"
    return attempt


def pause(o: StageOrder) -> None:
    o.prior_status = o.status
    o.status = "on_hold"


async def release(db: AsyncSession, s: Stage, row: ServiceRequest, user: User, renew: bool) -> bool:
    o, p = s.order, s.due
    estimate = await db.get(PricingEstimate, s.quote.estimate_id)
    if (
        not estimate
        or p.status != "paid"
        or row.status == "cancelled"
        or row.revision != estimate.request_revision
        or row.canonical_spec_sha256 != estimate.spec_sha256
        or not s.quote.approved_by
    ):
        return False
    if o.stage == "design":
        design = await db.scalar(
            select(DesignProject).where(DesignProject.request_id == o.id).with_for_update()
        )
        if not design or str(design.approved_scope_id) != estimate.source_snapshot["scope"]["id"]:
            return False
        # Preserve M05's database lineage constraint. This marker alone never grants access.
        design.fixture_scope_id = design.approved_scope_id
        if design.state == "awaiting_payment":
            design.state = "designing"
    else:
        if not await simulation_holds.available(
            db, o, estimate, await clock(db), reserve=renew, renew=renew, actor=user.id
        ):
            return False
        hold = await db.get(MockHold, o.id)
        assert hold
        hold.status = "firm"
    o.released_by = user.id
    o.status = "confirmed"
    o.prior_status = None
    return True


async def review(
    db: AsyncSession, s: Stage, row: ServiceRequest, user: User, body: OwnerAction
) -> str:
    o, p, a, h = s.order, s.due, s.attempt, s.hold
    action = body.action
    if action == "reject" and a and a.status == "pending_verification":
        a.status = "rejected"
        p.status = "unpaid"
        o.status = "awaiting_payment"
    elif isinstance(body, VerifyTransfer):
        if (
            not a
            or a.status != "pending_verification"
            or a.method != "mock_transfer"
            or not a.receipt_hash
            or not s.assigned
        ):
            raise conflict()
        if p.currency != body.currency or body.amount != p.amount:
            raise conflict("amount_mismatch", "Only the exact full amount can be verified.")
        db.add(
            Credit(
                obligation_id=o.id,
                attempt_id=a.id,
                amount=p.amount,
                currency=p.currency,
                provider=a.method,
                transaction_key=normalized(body.reference),
                verified_by=user.id,
            )
        )
        a.status = "verified"
        p.status = "paid"
        if not await release(db, s, row, user, False):
            pause(o)
            if h:
                await capacity.expire(db, await clock(db))
                await capacity.release(db, o.id, user.id, "Settlement on hold")
                await release_stock(db, o.id, user.id, "Settlement on hold")
                h.status = "released"
            return "settlement_held"
    elif action == "hold":
        if h and h.status == "firm":
            await capacity.release(db, o.id, user.id, body.reason)
        pause(o)
    elif action == "resume":
        if p.status == "paid":
            if not await release(db, s, row, user, True):
                raise conflict(
                    "blocked_release", "Check scope, stock and capacity before resuming."
                )
        else:
            o.status = o.prior_status or "awaiting_payment"
            o.prior_status = None
    elif action == "cancel" and p.status == "unpaid":
        o.status = p.status = "cancelled"
        o.prior_status = None
        if a and a.status == "initiated":
            a.status = "failed"
    elif action == "request_refund" and p.status == "paid":
        o.prior_status = None
        o.status = "refund_pending"
    elif isinstance(body, CompleteRefund):
        credit = await db.get(Credit, o.id)
        if not credit:
            raise conflict()
        ref = normalized(body.reference)
        if ref == credit.transaction_key:
            raise conflict("refund_reference", "Enter a distinct mock refund transaction.")
        db.add(
            Refund(
                obligation_id=o.id,
                amount=p.amount,
                currency=p.currency,
                approved_by=user.id,
                reference=ref,
                reason=body.reason,
            )
        )
        o.status = p.status = "refunded"
    else:
        raise conflict()
    if h and o.status in {"refund_pending", "cancelled", "refunded"}:
        await capacity.release(db, o.id, user.id, action)
        await release_stock(db, o.id, user.id, action)
        h.status = "released"
    return action


async def command(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    principal: Principal,
    key: str,
    rid: UUID,
    body: CustomerAction | OwnerAction,
    *,
    owner: bool,
) -> Result:
    require_simulation(settings)

    async def replay(db: AsyncSession, user: User) -> None:
        await load(db, rid, user, owner)

    async def apply(db: AsyncSession, user: User) -> Result:
        authorize(user, owner)
        await configuration_lock(db)
        row = await locked_request(db, user, rid, None)
        if isinstance(body, Start) and body.action == "create":
            # Compatibility for pre-M09 accepted offers. Never backfill expired history.
            quote = await db.get(Quotation, body.quotation_id)
            if (
                owner
                or body.version
                or not quote
                or quote.request_id != rid
                or not quote.expires_at
                or quote.expires_at <= await clock(db)
                or (await db.get(StageOrder, rid)) is not None
            ):
                raise conflict()
            await basis(db, row, quote.estimate_id)
            order = await materialize(db, row, quote, user)
        else:
            stage = await load(db, rid, user, owner)
            order = stage.order
            run = await db.get(Run, rid)
            if order.version != body.version or body.action not in stage.actions(
                owner, await clock(db), run
            ):
                raise conflict()
            if isinstance(body, (Start, Evidence)):
                attempt = await checkout(db, row, stage, body)
                await log(db, order, user, body.action, attempt=attempt)
            else:
                action = await review(db, stage, row, user, body)
                await log(db, order, user, action, body.reason, stage.attempt)
        return Result.model_validate(dict(order_id=rid, version=order.version, status=order.status))

    try:
        return await execute_command(
            factory,
            settings,
            principal,
            f"order.{owner}:{rid}",
            key,
            body.model_dump(mode="json"),
            Result,
            apply,
            replay,
        )
    except IntegrityError as error:
        if getattr(error.orig, "sqlstate", None) == "23505":
            raise conflict(
                "duplicate_payment", "This reference or receipt has already been recorded."
            ) from error
        raise
