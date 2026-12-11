from datetime import datetime

from pydantic import BaseModel, ConfigDict, JsonValue


class OperationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    approval_id: int
    action: str
    parameters: dict[str, JsonValue]
    idempotency_key: str
    external_operation_id: str | None
    status: str
    result: dict[str, JsonValue] | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
