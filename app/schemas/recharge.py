from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.message import MessageRead


# 兼容运营商数据库的整数金额字段，金额单位为元。
RechargeAmount = Annotated[int, Field(strict=True, gt=0, le=2_147_483_647)]


class RechargeConfirmation(BaseModel):
    confirmation_id: str
    phone_tail: str
    amount: RechargeAmount


class RechargeAwaitingConfirmation(RechargeConfirmation):
    status: Literal["awaiting_confirmation"] = "awaiting_confirmation"
    message: str = "充值请求待确认，尚未提交给运营商。"


class RechargeResult(BaseModel):
    confirmation_id: str
    amount: RechargeAmount
    status: Literal["pending", "succeeded", "failed", "unknown"]
    recharge_id: str | None = None
    message: str


class RechargeFollowUpResponse(BaseModel):
    result: RechargeResult
    message: MessageRead
