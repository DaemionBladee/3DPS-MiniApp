"""Scheduling calendars, time reservations and immutable owner decisions."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated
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
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models import Base

Identity = Annotated[
    UUID, mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
]
Instant = Annotated[datetime, mapped_column(DateTime(timezone=True))]
Created = Annotated[
    datetime, mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
]


class PhysicalPrinter(Base):
    __tablename__ = "physical_printers"
    __table_args__ = (
        CheckConstraint(
            "status IN ('offline','maintenance','ready') AND nozzle_mm>0 AND (status<>'ready' OR (calibrated AND installed_at IS NOT NULL))"
        ),
    )
    id: Mapped[Identity]
    printer_model_id: Mapped[UUID] = mapped_column(ForeignKey("virtual_printer_models.id"))
    display_name: Mapped[str] = mapped_column(String(64), unique=True)
    serial_number: Mapped[str | None] = mapped_column(String(100), unique=True)
    nozzle_mm: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    installed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    calibrated: Mapped[bool] = mapped_column(server_default=text("false"))
    status: Mapped[str] = mapped_column(String(16), server_default="offline")


class VirtualPrinter(Base):
    __tablename__ = "virtual_printers"
    __table_args__ = (
        UniqueConstraint("id", "printer_model_id"),
        CheckConstraint(
            "status IN ('ready','maintenance') AND version>0 AND window_end>window_start AND window_end-window_start<=interval '7 days'"
        ),
        CheckConstraint("material IN ('dev-pla','dev-petg','both')"),
    )
    id: Mapped[Identity]
    printer_model_id: Mapped[UUID] = mapped_column(ForeignKey("virtual_printer_models.id"))
    display_name: Mapped[str] = mapped_column(String(64), unique=True)
    material: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    window_start: Mapped[Instant]
    window_end: Mapped[Instant]
    version: Mapped[int] = mapped_column(server_default="1")


class CapacityHold(Base):
    __tablename__ = "capacity_holds"
    __table_args__ = (
        ForeignKeyConstraint(
            ["lane_id", "printer_model_id"],
            ["virtual_printers.id", "virtual_printers.printer_model_id"],
        ),
        ForeignKeyConstraint(
            ["order_item_id", "order_id", "customer_id"],
            ["request_items.id", "request_items.request_id", "request_items.customer_id"],
        ),
        CheckConstraint(
            "quantity>0 AND estimated_seconds>0 AND window_end=window_start+estimated_seconds*interval '1 second'"
        ),
        CheckConstraint(
            "status IN ('held','confirmed','expired','invalidated','released') AND expires_at<=window_start"
        ),
        Index("ix_capacity_order", "order_id", "status"),
        Index("ix_capacity_expiry", "status", "expires_at"),
    )
    id: Mapped[Identity]
    order_id: Mapped[UUID] = mapped_column(ForeignKey("stage_orders.id"))
    order_item_id: Mapped[UUID]
    customer_id: Mapped[UUID]
    printer_model_id: Mapped[UUID]
    lane_id: Mapped[UUID]
    profile_id: Mapped[UUID] = mapped_column(ForeignKey("slicer_profiles.id"))
    quantity: Mapped[int]
    estimated_seconds: Mapped[int]
    window_start: Mapped[Instant]
    window_end: Mapped[Instant]
    expires_at: Mapped[Instant]
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[Created]


class Assignment(Base):
    __tablename__ = "job_assignments"
    __table_args__ = (
        CheckConstraint(
            "planned_end_at>planned_start_at AND revision>0 AND status IN ('approved','superseded','released')"
        ),
        CheckConstraint(
            "(mode='simulation' AND virtual_printer_id IS NOT NULL AND physical_printer_id IS NULL) OR (mode='live' AND physical_printer_id IS NOT NULL AND virtual_printer_id IS NULL)"
        ),
        Index("ix_assignment_order", "order_id", "revision"),
    )
    id: Mapped[Identity]
    order_id: Mapped[UUID] = mapped_column(ForeignKey("stage_orders.id"))
    hold_id: Mapped[UUID] = mapped_column(ForeignKey("capacity_holds.id"), unique=True)
    mode: Mapped[str] = mapped_column(String(16))
    virtual_printer_id: Mapped[UUID | None] = mapped_column(ForeignKey("virtual_printers.id"))
    physical_printer_id: Mapped[UUID | None] = mapped_column(ForeignKey("physical_printers.id"))
    slicer_profile_id: Mapped[UUID] = mapped_column(ForeignKey("slicer_profiles.id"))
    planned_start_at: Mapped[Instant]
    planned_end_at: Mapped[Instant]
    assigned_by_owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[Created]
    revision: Mapped[int]
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16))


class ScheduleEvent(Base):
    __tablename__ = "schedule_events"
    __table_args__ = (
        Index("ix_schedule_history", "order_id", "created_at"),
        CheckConstraint("actor_id IS NOT NULL OR kind IN ('expired','invalidated')"),
    )
    id: Mapped[Identity]
    order_id: Mapped[UUID | None] = mapped_column(ForeignKey("stage_orders.id"))
    printer_id: Mapped[UUID | None] = mapped_column(ForeignKey("virtual_printers.id"))
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(24))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[Created]
