from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, StringConstraints, model_validator

from app.api.business_schemas import CreateRequest
from app.api.order_schemas import Version
from app.database.models import Role
from app.services.alerts import Category


class Subscription(Version):
    quotations: bool
    orders: bool
    production: bool
    support: bool


class Notice(BaseModel):
    id: UUID
    title: str
    category: Category
    path: str
    priority: bool
    created_at: datetime
    unread: bool


class Inbox(BaseModel):
    items: list[Notice]
    more: bool
    unread: int
    preferences: Subscription


class Failure(BaseModel):
    id: UUID
    title: str
    recipient: Role
    error: str
    attempts: int
    correlation_id: UUID
    created_at: datetime
    retry_at: datetime | None


class Failures(BaseModel):
    items: list[Failure]
    more: bool
    dead: int
    retrying: int


class CommunicationResult(BaseModel):
    version: int


class Reply(Version):
    action: Literal["reply", "resolve"]
    message: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] = ""

    @model_validator(mode="after")
    def content(self) -> "Reply":
        CreateRequest.safe_notes(self.message)
        if bool(self.message) != (self.action == "reply"):
            raise ValueError("Write a message or resolve the thread.")
        return self


class Topic(BaseModel):
    id: UUID
    stage: str
    customer: str | None
    state: Literal["new", "owner", "customer", "resolved"]
    version: int
    updated_at: datetime
    path: str


class Topics(BaseModel):
    items: list[Topic]
    more: bool


class SupportEntry(BaseModel):
    sequence: int
    author_role: Role
    body: str
    resolved: bool
    created_at: datetime


class Conversation(BaseModel):
    topic: Topic
    messages: list[SupportEntry]
    older: bool


class MoneyRow(BaseModel):
    currency: str
    payments: int
    credits: int
    received: Decimal
    refunds: int
    returned: Decimal
    net: Decimal
    awaiting_review: int


class UsageRow(BaseModel):
    material: str
    parts_g: Decimal
    waste_g: Decimal
    cost_mmk: Decimal


class Summary(BaseModel):
    mode: Literal["live", "simulation"]
    since: datetime | None
    until: datetime
    balances: list[MoneyRow]
    usage: list[UsageRow]
    total_cost_mmk: Decimal
    total_grams: Decimal
    waste_grams: Decimal
