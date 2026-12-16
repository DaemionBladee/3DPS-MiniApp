"""Owner stock commands and private read models. All quantities are decimal strings."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator

from app.api.business_schemas import BusinessInput, CreateRequest
from app.api.order_schemas import Reason
from app.api.pricing_schemas import ApiUUID
from app.intake.catalog import COLORS
from app.pricing.policies import Amount

Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=80),
    AfterValidator(CreateRequest.safe_notes),
]


def grams(value: Decimal) -> Decimal:
    if value > 100000000 or value != value.quantize(Decimal(".001")):
        raise ValueError("Use up to three decimal places in grams.")
    return value


Weight = Annotated[Amount, AfterValidator(grams)]


class ReceiveSpool(BusinessInput):
    kind: Literal["opening_stock", "purchase"]
    label: Annotated[
        str, StringConstraints(strip_whitespace=True, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,47}$")
    ]
    brand: Name
    material_key: Literal["dev-pla", "dev-petg"]
    color_key: Literal["dev-black", "dev-white"]
    diameter_mm: Literal["1.75", "2.85"]
    supplier: Name | None = None
    contact: Name | None = None
    location: Name
    grams: Weight
    tare_grams: Weight | None = None
    cost_total: Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,14})$")]
    minimum_g: Weight
    reason: Reason

    @model_validator(mode="after")
    def valid(self) -> Self:
        if (
            not self.grams
            or self.color_key not in COLORS[self.material_key]
            or (self.contact and not self.supplier)
        ):
            raise ValueError("Check net weight, color and supplier.")
        return self


class StockChange(BusinessInput):
    spool_id: ApiUUID
    version: int = Field(gt=0)
    reason: Reason


class Adjustment(StockChange):
    kind: Literal["count", "add", "remove", "return", "waste"]
    grams: Weight


class RecordUse(StockChange):
    reservation_id: ApiUUID
    grams: Weight
    wasted_grams: Weight


class ReorderPoint(StockChange):
    minimum_g: Weight


class StockResult(BaseModel):
    spool_id: UUID
    event_id: UUID


class SpoolRow(BaseModel):
    id: UUID
    version: int
    label: str
    location: str
    material: str
    color_key: str
    brand: str
    diameter_mm: Decimal
    on_hand: Decimal
    reserved: Decimal
    purchased_grams: Decimal
    minimum_g: Decimal
    variant_free: Decimal
    variant_id: UUID
    variant_version: int


class StockPage(BaseModel):
    rows: list[SpoolRow]
    total: int
    on_hand: Decimal
    reserved: Decimal
    low_variants: int
    spool_count: int


class Allocation(BaseModel):
    id: UUID
    order_id: UUID
    order_item_id: UUID
    status: str
    order_status: str
    grams: Decimal
    remaining_grams: Decimal
    expires_at: datetime


class Entry(BaseModel):
    id: UUID
    kind: str
    reason: str
    created_at: datetime
    grams: Decimal | None
    delta: Decimal
    waste: Decimal
    order_id: UUID | None
    order_item_id: UUID | None


class SpoolDetail(SpoolRow):
    supplier: str | None
    contact: str | None
    cost_total: Decimal
    tare_grams: Decimal | None
    purchased_at: datetime
    reservations: list[Allocation]
    more_reservations: bool
    events: list[Entry]
    more_events: bool
