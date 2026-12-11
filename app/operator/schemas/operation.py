from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RoamingRequest(BaseModel):
    """开通或关闭漫游请求。"""

    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(min_length=1, max_length=100)

EnableRoamingRequest = RoamingRequest

class OperationRead(BaseModel):
    """运营商结果操作"""
    model_config = ConfigDict(extra="forbid")

    operation_id: str
    line_id: str
    type: Literal["enable_roaming", "disable_roaming", "recharge"]
    status: Literal["pending", "succeeded", "failed"]
    created_at: datetime
    idempotency_key: str
