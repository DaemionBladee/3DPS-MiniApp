"""Versioned simulation documents and append-only workflow transitions."""

from datetime import datetime
from decimal import Decimal
from typing import Any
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


class Quotation(Base):
    __tablename__ = "quotations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["estimate_id", "request_id", "customer_id"],
            [
                "pricing_estimates.id",
                "pricing_estimates.request_id",
                "pricing_estimates.customer_id",
            ],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("request_id", "version"),
        UniqueConstraint("request_id", "id"),
        CheckConstraint(
            "mode='simulation_offer' AND version>0 AND currency_code IN ('MMK','XTR') AND total>0 AND total<=1000000000000000 AND total=trunc(total) AND validity_minutes BETWEEN 1 AND 1440",
            name="ck_quotation_terms",
        ),
        CheckConstraint(
            """(status='draft' AND issued_at IS NULL AND expires_at IS NULL AND approved_by IS NULL)
        OR (status IN ('test_issued','test_accepted','test_declined','test_expired','test_superseded') AND approved_by IS NOT NULL AND approved_by<>customer_id AND issued_at IS NOT NULL AND expires_at IS NOT NULL AND expires_at>issued_at)""",
            name="ck_quotation_status",
        ),
        CheckConstraint(
            "(status='test_accepted')=(accepted_at IS NOT NULL) AND (status='test_declined')=(rejected_at IS NOT NULL)",
            name="ck_quotation_response",
        ),
        Index(
            "uq_quotation_active",
            "request_id",
            unique=True,
            postgresql_where=text("status IN ('draft','test_issued','test_accepted')"),
        ),
        Index("ix_quotation_due", "expires_at", postgresql_where=text("status='test_issued'")),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    request_id: Mapped[UUID]
    customer_id: Mapped[UUID]
    version: Mapped[int]
    mode: Mapped[str] = mapped_column(String(20), server_default="simulation_offer")
    estimate_id: Mapped[UUID]
    status: Mapped[str] = mapped_column(String(20))
    currency_code: Mapped[str] = mapped_column(String(3))
    total: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    lines: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    notes: Mapped[str] = mapped_column(String(1500))
    internal_notes: Mapped[str] = mapped_column(String(1500))
    validity_minutes: Mapped[int]
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class QuotationReview(Base):
    __tablename__ = "quotation_reviews"
    __table_args__ = (
        ForeignKeyConstraint(
            ["request_id", "quotation_id"],
            ["quotations.request_id", "quotations.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "sequence>0 AND status IN ('pending_review','clarification_requested','changes_requested','draft','issued','accepted','rejected','expired')",
            name="ck_review_state",
        ),
    )
    request_id: Mapped[UUID] = mapped_column(
        ForeignKey("service_requests.id", ondelete="RESTRICT"), primary_key=True
    )
    sequence: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(32))
    quotation_id: Mapped[UUID | None]
    audit_id: Mapped[UUID] = mapped_column(
        ForeignKey("audit_logs.id", ondelete="RESTRICT"), unique=True
    )
