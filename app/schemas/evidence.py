from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, JsonValue


class EvidenceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1, max_length=32)
    kind: str = Field(min_length=1, max_length=64)
    data: dict[str, JsonValue]


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    source: str
    kind: str
    data: dict[str, JsonValue]
    created_at: datetime
