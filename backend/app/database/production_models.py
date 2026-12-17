"""Order-level operations are independent of settlement and the M11 calendar."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models import Base
from app.database.scheduling_models import Created, Identity


class Run(Base):
    __tablename__ = "production_runs"
    __table_args__ = (
        CheckConstraint(
            "mode='simulation' AND version>0 AND phase IN ('queued','paused','in_production','quality_control','review_required','ready_for_fulfillment','preparing','ready_for_pickup','shipped','fulfilled','completed')"
        ),
    )
    order_id: Mapped[UUID] = mapped_column(ForeignKey("stage_orders.id"), primary_key=True)
    mode: Mapped[str] = mapped_column(String(16), server_default="simulation")
    version: Mapped[int]
    phase: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[Created]


class Job(Base):
    __tablename__ = "production_jobs"
    __table_args__ = (
        UniqueConstraint("item_id", "attempt_number"),
        CheckConstraint("attempt_number>0 AND quantity>0 AND completed BETWEEN 0 AND quantity"),
        CheckConstraint(
            "status IN ('queued','running','paused','failed','completed','cancelled') AND (status IN ('completed','failed','cancelled'))=(ended_at IS NOT NULL) AND (status='cancelled' OR (status IN ('running','paused','completed','failed'))=(started_at IS NOT NULL))"
        ),
        CheckConstraint(
            "(status='completed' AND completed=quantity) OR (status='failed' AND completed<quantity) OR (status NOT IN ('completed','failed') AND completed=0)"
        ),
    )
    id: Mapped[Identity]
    order_id: Mapped[UUID] = mapped_column(ForeignKey("production_runs.order_id"), index=True)
    assignment_id: Mapped[UUID] = mapped_column(ForeignKey("job_assignments.id"), unique=True)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("request_items.id"))
    reprint_of_job_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("production_jobs.id"), unique=True
    )
    attempt_number: Mapped[int]
    quantity: Mapped[int]
    completed: Mapped[int] = mapped_column(server_default="0")
    status: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[Created]


class Inspection(Base):
    __tablename__ = "quality_inspections"
    __table_args__ = (
        CheckConstraint("passed>=0 AND rejected>=0 AND rework>=0 AND passed+rejected+rework>0"),
    )
    job_id: Mapped[UUID] = mapped_column(ForeignKey("production_jobs.id"), primary_key=True)
    passed: Mapped[int]
    rejected: Mapped[int]
    rework: Mapped[int]
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[Created]


class JobUsage(Base):
    __tablename__ = "job_usage"
    consumption_id: Mapped[UUID] = mapped_column(
        ForeignKey("material_consumptions.id"), primary_key=True
    )
    job_id: Mapped[UUID] = mapped_column(ForeignKey("production_jobs.id"), index=True)
    cost_mmk: Mapped[Decimal] = mapped_column(Numeric(22, 3))


class Delivery(Base):
    __tablename__ = "deliveries"
    __table_args__ = (CheckConstraint("method IN ('pickup','delivery') AND length(details)>=4"),)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("production_runs.order_id"), primary_key=True)
    method: Mapped[str] = mapped_column(String(12))
    details: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[Created]


class DesignDelivery(Base):
    __tablename__ = "design_deliveries"
    order_id: Mapped[UUID] = mapped_column(ForeignKey("production_runs.order_id"), primary_key=True)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("design_versions.id"), unique=True)
    file_id: Mapped[UUID] = mapped_column(ForeignKey("uploaded_files.id"))
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[Created]


class RunEvent(Base):
    __tablename__ = "production_events"
    __table_args__ = (
        UniqueConstraint("order_id", "version"),
        CheckConstraint(
            "length(reason)>=4 AND version>0 AND (downtime_minutes IS NULL OR (action='fail' AND downtime_minutes BETWEEN 0 AND 10080))"
        ),
    )
    id: Mapped[Identity]
    order_id: Mapped[UUID] = mapped_column(ForeignKey("production_runs.order_id"))
    version: Mapped[int]
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("production_jobs.id"))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    downtime_minutes: Mapped[int | None]
    action: Mapped[str] = mapped_column(String(32))
    phase: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[Created]
