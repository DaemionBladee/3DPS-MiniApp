"""Closed command sets. No customer-supplied amount, settlement or provider event."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.api.business_schemas import BusinessInput, CreateRequest
from app.api.pricing_schemas import ApiUUID
from app.api.progress import Progress
from app.api.quotation_schemas import PublicLine
from app.pricing.policies import Amount, Currency

Status = Literal[
    "awaiting_payment",
    "payment_under_review",
    "confirmed",
    "on_hold",
    "refund_pending",
    "refunded",
    "cancelled",
]
Reason = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=4, max_length=500),
    AfterValidator(CreateRequest.safe_notes),
]
Reference = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=6, max_length=64, pattern=r"^[a-zA-Z0-9 -]+$"
    ),
]


class Version(BusinessInput):
    version: int = Field(ge=0)


class AccountDetails(Version):
    bank_name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=2, max_length=80, pattern=r"^[^\p{C}]+$"
        ),
    ]
    account_name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=2, max_length=100, pattern=r"^[^\p{C}]+$"
        ),
    ]
    account_number: Annotated[
        str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{6,34}$")
    ]


class Start(Version):
    action: Literal["create", "checkout"]
    quotation_id: ApiUUID


class Evidence(Version):
    action: Literal["submit_evidence"]
    receipt_base64: str = Field(min_length=1, max_length=699052)


class ReviewAction(Version):
    action: Literal["reject", "hold", "resume", "cancel", "request_refund"]
    reason: Reason


class VerifyTransfer(Version):
    action: Literal["verify"]
    reference: Reference
    amount: Amount
    currency: Literal["MMK"]
    reason: Reason


class CompleteRefund(Version):
    action: Literal["refund"]
    reference: Reference
    reason: Reason


CustomerAction = Annotated[Start | Evidence, Field(discriminator="action")]
OwnerAction = Annotated[
    ReviewAction | VerifyTransfer | CompleteRefund, Field(discriminator="action")
]


class Result(BaseModel):
    order_id: UUID
    version: int
    status: Status


class OrderRow(Result):
    mode: Literal["simulation"]
    stage: Literal["printing", "design"]
    category: Literal["physical_goods", "digital_goods"]
    currency: Currency
    amount: Decimal
    customer: str
    title: str
    payment: Literal["unpaid", "under_review", "paid", "disputed", "refunded", "cancelled"]
    due_at: datetime
    updated_at: datetime


class Orders(BaseModel):
    items: list[OrderRow]
    more: bool


class History(BaseModel):
    version: int
    action: str
    created_at: datetime
    reason: str | None


class OrderDetail(OrderRow):
    progress: Progress | None = None
    schedule_state: Literal["awaiting_assignment", "queued"] | None = None
    planned_start: datetime | None = None
    planned_end: datetime | None = None
    quotation_id: UUID
    quote_version: int
    project_id: UUID
    lines: list[PublicLine]
    notes: str
    server_time: datetime
    hold: Literal["held", "expired", "released", "firm"] | None
    hold_until: datetime | None
    bank_account: AccountDetails | None
    bank_configured: bool
    has_receipt: bool
    settlement_reference: str | None
    credited_at: datetime | None
    refunded_at: datetime | None
    history: list[History]
    actions: list[
        Literal[
            "checkout",
            "submit_evidence",
            "verify",
            "reject",
            "hold",
            "resume",
            "cancel",
            "request_refund",
            "refund",
        ]
    ]
