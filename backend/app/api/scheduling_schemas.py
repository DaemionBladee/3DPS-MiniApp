"""The owner selects a server-built plan. Neither durations nor approval identity are inputs."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator

from app.api.business_schemas import BusinessInput
from app.api.order_schemas import Reason
from app.api.pricing_schemas import ApiUUID

Time = Annotated[AwareDatetime, Field(strict=False)]
MaterialChoice = Literal["dev-pla", "dev-petg", "both"]


class NewPrinter(BusinessInput):
    model_id: ApiUUID
    display_name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=2, max_length=48, pattern=r"^[\w .-]+$"
        ),
    ]
    material: MaterialChoice
    window_start: Time
    window_end: Time
    reason: Reason


class ChangePrinter(BusinessInput):
    printer_id: ApiUUID
    version: int = Field(ge=1)
    status: Literal["ready", "maintenance"]
    window_start: Time | None = None
    window_end: Time | None = None
    reason: Reason

    @model_validator(mode="after")
    def window(self) -> Self:
        if (self.status == "ready" and (not self.window_start or not self.window_end)) or (
            self.status == "maintenance" and (self.window_start or self.window_end)
        ):
            raise ValueError("Ready printers require a complete shift.")
        return self


class ApprovePlan(BusinessInput):
    order_version: int = Field(gt=0)
    revision: int = Field(ge=0)
    token: str = Field(pattern="^[a-f0-9]{64}$")
    printer_id: ApiUUID | None = None
    start_at: Time | None = None
    reason: Reason


class ScheduleResult(BaseModel):
    id: UUID
    version: int


class ModelInfo(BaseModel):
    id: UUID
    name: str
    build: list[int]
    materials: list[str]
    nozzle: float


class PrinterInfo(BaseModel):
    id: UUID
    model_id: UUID
    name: str
    material: str
    version: int
    status: str
    start: datetime
    end: datetime
    reserved_seconds: int
    affected_orders: int


class PhysicalInfo(BaseModel):
    name: str
    status: str
    calibrated: bool


class Fleet(BaseModel):
    models: list[ModelInfo]
    printers: list[PrinterInfo]
    physical: list[PhysicalInfo]
    server_time: datetime


class Window(BaseModel):
    item_id: UUID
    printer_id: UUID
    printer: str
    profile: str
    quantity: int
    start: datetime
    end: datetime


class CapacityInfo(Window):
    in_production: bool = False
    order_id: UUID
    status: str
    expires_at: datetime | None


class HoldPage(BaseModel):
    items: list[CapacityInfo]
    more: bool


class QueueRow(BaseModel):
    order_id: UUID
    title: str
    customer: str
    state: Literal["awaiting_assignment", "queued", "on_hold"]
    start: datetime | None
    end: datetime | None
    quantity: int


class QueuePage(BaseModel):
    items: list[QueueRow]
    more: bool


class Decision(Window):
    revision: int
    status: str
    approved_at: datetime
    reason: str
    owner: str


class JobPlan(BaseModel):
    order_id: UUID
    order_version: int
    revision: int
    customer: str
    title: str
    state: Literal["queued", "awaiting_assignment", "on_hold"]
    token: str | None
    proposed: list[Window]
    history: list[Decision]
    more_history: bool
    options: list[PrinterInfo]
    message: str
