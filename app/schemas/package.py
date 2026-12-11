from typing import Literal

from pydantic import BaseModel

from app.operator.schemas.package import PackageAmount, PackageId, PackageStatus
from app.schemas.message import MessageRead


class PackageConfirmation(BaseModel):
    confirmation_id: str
    phone_tail: str
    previous_package_id: PackageId | None
    package_id: PackageId
    amount: PackageAmount


class PackagePreparation(BaseModel):
    message: str
    confirmation: PackageConfirmation | None = None


class PackageResult(PackageConfirmation):
    status: Literal["awaiting_confirmation", "succeeded", "insufficient_balance", "failed", "unknown"]
    balance: int | None = None
    shortfall: int | None = None
    package_status: PackageStatus | None = None
    message: str


class PackageFollowUpResponse(BaseModel):
    result: PackageResult
    message: MessageRead
