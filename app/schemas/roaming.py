from typing import Literal

from pydantic import BaseModel


class RoamingConfirmation(BaseModel):
    confirmation_id: str
    line_id: str
    enabled: bool


class RoamingAwaitingConfirmation(RoamingConfirmation):
    status: Literal["awaiting_confirmation"] = "awaiting_confirmation"
    message: str = "漫游变更待确认，尚未提交给运营商。"


class RoamingPreparation(BaseModel):
    message: str
    confirmation: RoamingConfirmation | None = None


class RoamingResult(RoamingConfirmation):
    status: Literal["already_configured", "pending", "succeeded", "failed", "unknown"]
    operation_id: str | None = None
    message: str
