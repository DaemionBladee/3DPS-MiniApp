"""Closed owner commands and distinct private and public work projections."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.api.inventory_schemas import Weight
from app.api.order_schemas import Reason, Version
from app.api.pricing_schemas import ApiUUID
from app.api.progress import Phase, Progress


class Decision(Version):
    reason: Reason


class Operate(Decision):
    action: Literal["start", "pause", "resume"]
    assignment_id: ApiUUID


class Output(Decision):
    action: Literal["finish", "fail", "cancel"]
    assignment_id: ApiUUID
    completed: int = Field(ge=0, le=1000)
    grams: Weight
    wasted_grams: Weight
    downtime_minutes: int | None = Field(default=None, ge=0, le=10080)


class Inspect(Decision):
    action: Literal["inspect"]
    assignment_id: ApiUUID
    passed: int = Field(ge=0, le=1000)
    rejected: int = Field(ge=0, le=1000)
    rework: int = Field(ge=0, le=1000)


class Retry(Decision):
    action: Literal["reprint"]
    assignment_id: ApiUUID
    token: str = Field(pattern="^[a-f0-9]{64}$")


class Dispatch(Decision):
    action: Literal["dispatch"]
    details: Reason


class Advance(Decision):
    action: Literal["prepare", "handover", "close"]


class ReleaseDesign(Decision):
    action: Literal["release_design"]
    design_version_id: ApiUUID


WorkCommand = Annotated[
    Operate | Output | Inspect | Retry | Dispatch | Advance | ReleaseDesign,
    Field(discriminator="action"),
]


class Proposal(BaseModel):
    quantity: int
    grams: Decimal
    printer: str
    start: datetime
    end: datetime
    token: str


class JobView(BaseModel):
    assignment_id: UUID
    job_id: UUID | None
    item: str
    printer: str
    start: datetime
    end: datetime
    status: Literal["queued", "running", "paused", "failed", "completed", "cancelled"]
    attempt: int
    parent: int | None
    quantity: int
    completed: int
    passed: int | None
    rejected: int
    rework: int
    grams: Decimal
    waste: Decimal
    cost: Decimal
    available: Decimal
    spools: list[str]
    retry: Proposal | None = None
    needs_retry: bool = False
    can_start: bool = False


class WorkEvent(BaseModel):
    downtime_minutes: int | None = None
    action: str
    reason: str
    created_at: datetime
    job_id: UUID | None


class WorkDetail(BaseModel):
    order_id: UUID
    title: str
    customer: str
    version: int
    progress: Progress
    jobs: list[JobView]
    notes: str
    scope: str | None = None
    digital: bool = False
    design_id: UUID | None = None
    release_version: UUID | None = None
    release_name: str | None = None
    events: list[WorkEvent]
    more: bool


class WorkRow(BaseModel):
    order_id: UUID
    customer: str
    title: str
    phase: Phase
    stage: str


class WorkPage(BaseModel):
    items: list[WorkRow]
    more: bool


class WorkResult(BaseModel):
    version: int
    phase: Phase
