
from pydantic import BaseModel, ConfigDict, Field

from app.operator.schemas.package import PackageStatus


class AccountRead(BaseModel):
    """账户信息响应"""
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    phone_number: str
    line_id: str
    customer_name: str
    balance: int = Field(ge=0, description="账户余额，单位：元（整数）")
    package_id: str | None = None
    package_status: PackageStatus | None = None
