from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

Phase = Literal[
    "queued",
    "paused",
    "in_production",
    "quality_control",
    "review_required",
    "ready_for_fulfillment",
    "preparing",
    "ready_for_pickup",
    "shipped",
    "fulfilled",
    "completed",
    "design_review",
    "design_approved",
]


class Milestone(BaseModel):
    phase: Phase
    recorded_at: datetime


class Progress(BaseModel):
    milestones: list[Milestone] = []
    phase: Phase
    total: int = 0
    passed: int = 0
    method: Literal["pickup", "delivery"] | None = None
    details: str | None = None
    file_id: UUID | None = None
    file_name: str | None = None
    design_version: int | None = None
