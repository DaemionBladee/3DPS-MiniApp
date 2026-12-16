"""M09 shares a stage request's UUID across the order and its sole obligation."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models import Base


class StageOrder(Base):
    __tablename__ = "stage_orders"
    __table_args__ = (
        ForeignKeyConstraint(["id", "quotation_id"], ["quotations.request_id", "quotations.id"]),
        ForeignKeyConstraint(
            ["id", "customer_id", "stage"],
            ["service_requests.id", "service_requests.customer_id", "service_requests.stage_kind"],
        ),
        UniqueConstraint("project_id", "stage"),
        CheckConstraint("mode='simulation' AND version>=1"),
        CheckConstraint(
            "status IN ('awaiting_payment','payment_under_review','confirmed','on_hold','refund_pending','refunded','cancelled')"
        ),
        CheckConstraint("(status='on_hold') = (prior_status IS NOT NULL)"),
        CheckConstraint("status<>'confirmed' OR released_by IS NOT NULL"),
        Index("ix_stage_queue", "status", "updated_at"),
        Index("ix_customer_orders", "customer_id", "updated_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("service_projects.id"))
    customer_id: Mapped[UUID]
    stage: Mapped[str] = mapped_column(String(16))
    quotation_id: Mapped[UUID] = mapped_column(unique=True)
    mode: Mapped[str] = mapped_column(String(16), server_default="simulation")
    version: Mapped[int]
    status: Mapped[str] = mapped_column(String(24))
    prior_status: Mapped[str | None] = mapped_column(String(24))
    released_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Obligation(Base):
    __tablename__ = "payment_obligations"
    __table_args__ = (
        CheckConstraint("mode='simulation' AND amount>0 AND amount=trunc(amount)"),
        CheckConstraint(
            "(category='digital_goods' AND currency IN ('MMK','XTR')) OR (category='physical_goods' AND currency='MMK')"
        ),
        CheckConstraint(
            "status IN ('unpaid','under_review','paid','refunded','disputed','cancelled')"
        ),
        UniqueConstraint("id", "amount", "currency"),
    )
    id: Mapped[UUID] = mapped_column(ForeignKey("stage_orders.id"), primary_key=True)
    mode: Mapped[str] = mapped_column(String(16), server_default="simulation")
    category: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(20))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MockHold(Base):
    __tablename__ = "simulation_holds"
    __table_args__ = (
        CheckConstraint(
            "status IN ('held','firm','released') AND jsonb_typeof(demand)='object' AND demand<>'{}'::jsonb"
        ),
    )
    order_id: Mapped[UUID] = mapped_column(ForeignKey("stage_orders.id"), primary_key=True)
    fixture_id: Mapped[UUID | None] = mapped_column(ForeignKey("pricing_availability_fixtures.id"))
    demand: Mapped[dict[str, str]] = mapped_column(JSONB)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(10))


class Attempt(Base):
    __tablename__ = "payment_attempts"
    __table_args__ = (
        UniqueConstraint("id", "obligation_id"),
        CheckConstraint(
            "status IN ('initiated','pending_verification','verified','rejected','failed')"
        ),
        CheckConstraint("method IN ('sandbox_stars','mock_transfer')"),
        CheckConstraint(
            "receipt IS NULL OR (method='mock_transfer' AND octet_length(receipt)<=524288)"
        ),
        Index(
            "uq_payment_attempt_open",
            "obligation_id",
            unique=True,
            postgresql_where=text("status IN ('initiated','pending_verification')"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    obligation_id: Mapped[UUID] = mapped_column(ForeignKey("payment_obligations.id"))
    method: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(24))
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    reference: Mapped[str | None] = mapped_column(String(64))
    receipt: Mapped[bytes | None] = mapped_column(deferred=True)
    receipt_hash: Mapped[str | None] = mapped_column(String(64), unique=True)


class StarsEvent(Base):
    __tablename__ = "sandbox_stars_events"
    __table_args__ = (
        UniqueConstraint("attempt_id", "kind"),
        CheckConstraint(
            "kind IN ('pre_checkout_query','successful_payment') AND amount>0 AND currency='XTR' AND category='digital_goods'"
        ),
    )
    event_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("payment_attempts.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    currency: Mapped[str] = mapped_column(String(3))
    category: Mapped[str] = mapped_column(String(20))
    buyer_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Credit(Base):
    __tablename__ = "payment_credits"
    __table_args__ = (
        ForeignKeyConstraint(
            ["attempt_id", "obligation_id"],
            ["payment_attempts.id", "payment_attempts.obligation_id"],
        ),
        ForeignKeyConstraint(
            ["obligation_id", "amount", "currency"],
            [
                "payment_obligations.id",
                "payment_obligations.amount",
                "payment_obligations.currency",
            ],
        ),
        UniqueConstraint("provider", "merchant", "transaction_key", name="uq_settlement"),
        CheckConstraint(
            "mode='simulation' AND merchant='3dps-sandbox' AND length(transaction_key)>0"
        ),
        CheckConstraint(
            "(provider='sandbox_stars' AND currency='XTR' AND provider_event_id IS NOT NULL AND verified_by IS NULL) OR (provider='mock_transfer' AND currency='MMK' AND provider_event_id IS NULL AND verified_by IS NOT NULL)"
        ),
    )
    obligation_id: Mapped[UUID] = mapped_column(primary_key=True)
    attempt_id: Mapped[UUID] = mapped_column(unique=True)
    mode: Mapped[str] = mapped_column(String(16), server_default="simulation")
    amount: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    currency: Mapped[str] = mapped_column(String(3))
    provider: Mapped[str] = mapped_column(String(20))
    merchant: Mapped[str] = mapped_column(String(24), server_default="3dps-sandbox")
    transaction_key: Mapped[str] = mapped_column(String(100))
    provider_event_id: Mapped[str | None] = mapped_column(
        ForeignKey("sandbox_stars_events.event_id"), unique=True
    )
    verified_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Refund(Base):
    __tablename__ = "payment_refunds"
    __table_args__ = (
        ForeignKeyConstraint(
            ["obligation_id", "amount", "currency"],
            [
                "payment_obligations.id",
                "payment_obligations.amount",
                "payment_obligations.currency",
            ],
        ),
    )
    obligation_id: Mapped[UUID] = mapped_column(
        ForeignKey("payment_credits.obligation_id"), primary_key=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    currency: Mapped[str] = mapped_column(String(3))
    reference: Mapped[str] = mapped_column(String(128), unique=True)
    approved_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(String(500))
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class OrderEvent(Base):
    __tablename__ = "order_events"
    order_id: Mapped[UUID] = mapped_column(ForeignKey("stage_orders.id"), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    audit_id: Mapped[UUID] = mapped_column(ForeignKey("audit_logs.id"), unique=True)
    attempt_id: Mapped[UUID | None] = mapped_column(ForeignKey("payment_attempts.id"))
    action: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BankAccount(Base):
    """Append-only simulation account settings. Preserve leading zeroes."""

    __tablename__ = "bank_accounts"
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    bank_name: Mapped[str] = mapped_column(String(80))
    account_name: Mapped[str] = mapped_column(String(100))
    account_number: Mapped[str] = mapped_column(String(34))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OrderBankAccount(Base):
    __tablename__ = "order_bank_accounts"
    order_id: Mapped[UUID] = mapped_column(ForeignKey("stage_orders.id"), primary_key=True)
    account_version: Mapped[int] = mapped_column(ForeignKey("bank_accounts.version"))
