"""Separate public documents from private costing and draft commands."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, field_serializer, field_validator

from app.api.business_schemas import BusinessInput, CreateRequest
from app.api.pricing_schemas import ApiUUID, OwnerEstimate
from app.domain.types import ServiceType, StageKind
from app.pricing.policies import Amount, Currency

State = Literal[
    "pending_review",
    "clarification_requested",
    "changes_requested",
    "draft",
    "issued",
    "accepted",
    "rejected",
    "expired",
]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Guard(BusinessInput):
    sequence: int = Field(ge=0)
    version: int = Field(ge=0)


class MessageCommand(Guard):
    message: ShortText

    @field_validator("message")
    @classmethod
    def safe(cls, value: str) -> str:
        return CreateRequest.safe_notes(value)


class ReviewDecision(MessageCommand):
    action: Literal["clarify", "reject"]


class Proceed(Guard):
    action: Literal["approve", "revise"]
    estimate_id: ApiUUID


class EditLine(BusinessInput):
    description: str = Field(min_length=1, max_length=180)
    quantity: int = Field(ge=1, le=99999)
    unit_price: Amount

    @field_validator("description")
    @classmethod
    def label(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A line needs a description")
        return CreateRequest.safe_notes(value.strip())


class EditDraft(Guard):
    action: Literal["save"]
    estimate_id: ApiUUID
    lines: list[EditLine] = Field(min_length=1, max_length=30)
    validity_minutes: int = Field(ge=1, le=1440)
    notes: str = Field(max_length=1500)
    internal_notes: str = Field(max_length=1500)

    @field_validator("notes", "internal_notes")
    @classmethod
    def safe(cls, value: str) -> str:
        return CreateRequest.safe_notes(value.strip())


class Publish(Guard):
    action: Literal["publish"]


class Answer(MessageCommand):
    action: Literal["reply", "request_change"]


class Accept(Guard):
    action: Literal["accept"]


class Decline(Guard):
    action: Literal["decline"]
    message: ShortText | None = None

    @field_validator("message")
    @classmethod
    def safe(cls, value: str | None) -> str | None:
        return CreateRequest.safe_notes(value) if value else None


OwnerCommand = Annotated[
    ReviewDecision | Proceed | EditDraft | Publish, Field(discriminator="action")
]
CustomerCommand = Annotated[Answer | Accept | Decline, Field(discriminator="action")]


class Receipt(BaseModel):
    sequence: int
    status: State


class PublicLine(BaseModel):
    description: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal

    @field_serializer("unit_price", "subtotal", when_used="json")
    def decimal_string(
        self, value: Decimal
    ) -> Annotated[str, Field(pattern=r"^[0-9]+(?:\.[0-9]{1,8})?$")]:
        # A saved price must remain valid input when the owner reopens the draft.
        return format(value, "f")


class Document(BaseModel):
    id: UUID
    version: int
    mode: Literal["simulation_offer"]
    status: Literal[
        "draft", "test_issued", "test_declined", "test_accepted", "test_expired", "test_superseded"
    ]
    currency_code: Currency
    total: Decimal
    lines: list[PublicLine]
    notes: str
    validity_minutes: int
    issued_at: datetime | None
    expires_at: datetime | None
    accepted_at: datetime | None
    rejected_at: datetime | None
    policy_version: int
    estimate_id: UUID
    deliverables: str | None
    print_seconds: int | None


class PrivateDocument(Document):
    internal_notes: str


class QueueItem(BaseModel):
    request_id: UUID
    stage: StageKind
    service_type: ServiceType
    title: str
    customer: str
    submitted_at: datetime
    status: State
    version: int
    total: Decimal | None
    currency_code: Currency | None
    expires_at: datetime | None


class Queue(BaseModel):
    counts: dict[str, int]
    items: list[QueueItem]
    more: bool


class Entry(BaseModel):
    sequence: int
    action: str
    version: int
    message: str | None
    created_at: datetime


class Requirement(BaseModel):
    description: str
    quantity: int
    details: str
    special: str


class ReviewBase(BaseModel):
    item: QueueItem
    sequence: int
    requirements: list[Requirement]
    customer_notes: str
    fulfillment: str
    history: list[Entry]
    order_exists: bool
    can_accept: bool
    server_time: datetime


class CustomerReview(ReviewBase):
    documents: list[Document]


class OwnerReview(ReviewBase):
    username: str | None
    revision: int
    spec_sha256: str
    estimate: OwnerEstimate | None
    can_prepare: bool
    documents: list[PrivateDocument]
