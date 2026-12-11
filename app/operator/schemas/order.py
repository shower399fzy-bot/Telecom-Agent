from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict,Field


class RechargeRequest(BaseModel):
    """充值请求"""
    model_config = ConfigDict(extra="forbid")

    amount: int = Field(gt=0, description="充值金额，单位：元")
    idempotency_key: str = Field(min_length=1, max_length=100)
class OrderRead(BaseModel):
    """充值记录响应"""
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    recharge_id: str
    account_line_id: str
    amount: int = Field(gt=0, description="充值金额，单位：元")
    created_at: datetime
    idempotency_key: str
    status: Literal["pending", "succeeded", "failed"]


