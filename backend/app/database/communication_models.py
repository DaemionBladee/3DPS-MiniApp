"""Private correspondence and delivery records. The M03 outbox is the only queue."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models import Base


class Preferences(Base):
    __tablename__ = "notification_preferences"
    __table_args__ = (CheckConstraint("version>0 AND role IN ('customer','owner')"),)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(16), primary_key=True)
    version: Mapped[int]
    quotations: Mapped[bool]
    orders: Mapped[bool]
    production: Mapped[bool]
    support: Mapped[bool]


class DeliveryLog(Base):
    __tablename__ = "notification_delivery_log"
    __table_args__ = (
        CheckConstraint("result IN ('sent','suppressed','retry','dead','requeued') AND attempt>=0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    event_id: Mapped[UUID] = mapped_column(ForeignKey("notification_outbox.id"), index=True)
    attempt: Mapped[int]
    result: Mapped[str] = mapped_column(String(16))
    error_code: Mapped[str | None] = mapped_column(String(32))
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class Thread(Base):
    __tablename__ = "support_threads"
    __table_args__ = (CheckConstraint("version>0 AND state IN ('owner','customer','resolved')"),)
    request_id: Mapped[UUID] = mapped_column(ForeignKey("service_requests.id"), primary_key=True)
    state: Mapped[str] = mapped_column(String(16))
    version: Mapped[int]
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Message(Base):
    __tablename__ = "support_messages"
    __table_args__ = (
        CheckConstraint(
            "sequence>0 AND author_role IN ('owner','customer') AND (resolved OR length(trim(body))>0)"
        ),
    )
    request_id: Mapped[UUID] = mapped_column(
        ForeignKey("support_threads.request_id"), primary_key=True
    )
    sequence: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    author_role: Mapped[str] = mapped_column(String(16))
    body: Mapped[str] = mapped_column(String(1500))
    resolved: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
