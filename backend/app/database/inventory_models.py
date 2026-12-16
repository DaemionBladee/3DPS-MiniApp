"""M10 spool book. Quantity is always derived from signed entries, never a counter."""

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
Stamp = Annotated[datetime, mapped_column(DateTime(timezone=True), server_default=func.now())]
Weight = Annotated[Decimal, mapped_column(Numeric(18, 3))]


class Material(Base):
    __tablename__ = "materials"
    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    type_name: Mapped[str] = mapped_column(String(40), unique=True)


class Variant(Base):
    __tablename__ = "material_variants"
    __table_args__ = (
        UniqueConstraint("material_key", "color_key", "brand", "grade", "diameter_mm"),
        CheckConstraint("minimum_g>=0 AND diameter_mm BETWEEN 1.5 AND 3 AND version>0"),
    )
    id: Mapped[Identity]
    material_key: Mapped[str] = mapped_column(ForeignKey("materials.key"))
    color_key: Mapped[str] = mapped_column(String(32))
    brand: Mapped[str] = mapped_column(String(80))
    grade: Mapped[str] = mapped_column(String(60))
    diameter_mm: Mapped[Decimal] = mapped_column(Numeric(4, 2))
    minimum_g: Mapped[Weight]
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    version: Mapped[int] = mapped_column(server_default="1")


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[Identity]
    name: Mapped[str] = mapped_column(String(100), unique=True)
    contact: Mapped[str] = mapped_column(String(150))


class Spool(Base):
    __tablename__ = "filament_spools"
    __table_args__ = (
        UniqueConstraint("id", "variant_id"),
        CheckConstraint(
            "mode='simulation' AND purchased_grams>0 AND tare_grams>=0 AND cost_total>=0 AND version>0"
        ),
        Index("ix_spool_variant", "variant_id", "purchased_at"),
    )
    id: Mapped[Identity]
    mode: Mapped[str] = mapped_column(String(16), server_default="simulation")
    label: Mapped[str] = mapped_column(String(48), unique=True)
    variant_id: Mapped[UUID] = mapped_column(ForeignKey("material_variants.id"))
    supplier_id: Mapped[UUID | None] = mapped_column(ForeignKey("suppliers.id"))
    purchased_grams: Mapped[Weight]
    tare_grams: Mapped[Weight | None]
    cost_total: Mapped[Decimal] = mapped_column(Numeric(18, 0))
    purchased_at: Mapped[Stamp]
    location: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(server_default="1")


class Reservation(Base):
    __tablename__ = "material_reservations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["order_item_id", "order_id", "customer_id"],
            ["request_items.id", "request_items.request_id", "request_items.customer_id"],
        ),
        ForeignKeyConstraint(
            ["spool_id", "variant_id"], ["filament_spools.id", "filament_spools.variant_id"]
        ),
        UniqueConstraint("id", "spool_id"),
        CheckConstraint(
            "grams>0 AND remaining_grams BETWEEN 0 AND grams AND ((status IN ('held','firm') AND remaining_grams>0) OR (status IN ('expired','released','consumed') AND remaining_grams=0)) AND (status<>'held' OR grams=remaining_grams)"
        ),
        Index("ix_material_active", "spool_id", "status", "expires_at"),
        Index("ix_material_order", "order_id", "status"),
        Index("ix_material_expiry", "status", "expires_at"),
    )
    id: Mapped[Identity]
    order_id: Mapped[UUID] = mapped_column(ForeignKey("stage_orders.id"))
    order_item_id: Mapped[UUID]
    customer_id: Mapped[UUID]
    variant_id: Mapped[UUID]
    spool_id: Mapped[UUID]
    grams: Mapped[Weight]
    remaining_grams: Mapped[Weight]
    status: Mapped[str] = mapped_column(String(12))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[Stamp]


class StockEvent(Base):
    __tablename__ = "inventory_events"
    __table_args__ = (
        Index("ix_variant_events", "variant_id", "created_at"),
        Index("ix_inventory_history", "spool_id", "created_at"),
        CheckConstraint("actor_id IS NOT NULL OR kind='expired'"),
    )
    id: Mapped[Identity]
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    variant_id: Mapped[UUID] = mapped_column(ForeignKey("material_variants.id"))
    spool_id: Mapped[UUID | None] = mapped_column(ForeignKey("filament_spools.id"))
    reservation_id: Mapped[UUID | None] = mapped_column(ForeignKey("material_reservations.id"))
    kind: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(String(500))
    grams: Mapped[Weight | None]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class Consumption(Base):
    __tablename__ = "material_consumptions"
    __table_args__ = (
        Index("ix_consumption_spool", "spool_id"),
        Index("ix_consumption_reservation", "reservation_id"),
        ForeignKeyConstraint(
            ["reservation_id", "spool_id"],
            ["material_reservations.id", "material_reservations.spool_id"],
        ),
        CheckConstraint("grams>=0 AND wasted_grams>=0 AND grams+wasted_grams>0"),
    )
    id: Mapped[UUID] = mapped_column(ForeignKey("inventory_events.id"), primary_key=True)
    reservation_id: Mapped[UUID]
    spool_id: Mapped[UUID]
    grams: Mapped[Weight]
    wasted_grams: Mapped[Weight]
    recorded_at: Mapped[Stamp]


class Movement(Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        Index("ix_usage_event", "consumption_id"),
        CheckConstraint(
            "(kind IN ('opening_stock','purchase','return') AND delta_grams>0) OR (kind IN ('consume','waste') AND delta_grams<0) OR (kind='adjustment' AND delta_grams<>0)"
        ),
        CheckConstraint(
            "(kind='consume' AND consumption_id IS NOT NULL) OR (kind='waste') OR (kind NOT IN ('consume','waste') AND consumption_id IS NULL)"
        ),
        CheckConstraint("consumption_id IS NULL OR consumption_id=event_id"),
        UniqueConstraint("event_id", "kind"),
        Index(
            "uq_spool_initial",
            "spool_id",
            unique=True,
            postgresql_where=text("kind IN ('opening_stock','purchase')"),
        ),
        Index("ix_movement_spool", "spool_id"),
    )
    id: Mapped[Identity]
    event_id: Mapped[UUID] = mapped_column(ForeignKey("inventory_events.id"))
    spool_id: Mapped[UUID] = mapped_column(ForeignKey("filament_spools.id"))
    consumption_id: Mapped[UUID | None] = mapped_column(ForeignKey("material_consumptions.id"))
    kind: Mapped[str] = mapped_column(String(20))
    delta_grams: Mapped[Weight]
