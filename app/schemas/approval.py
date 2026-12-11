from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue


class ApprovalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: int = Field(gt=0)
    action: str = Field(min_length=1, max_length=64)
    parameters: dict[str, JsonValue]


class ApprovalReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    review_comment: str | None = None


class ApprovalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    evidence_id: int
    action: str
    parameters: dict[str, JsonValue]
    status: str
    reviewed_by: str | None
    reviewed_at: datetime | None
    review_comment: str | None
    created_at: datetime
