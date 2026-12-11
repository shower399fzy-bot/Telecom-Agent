import re
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


PackageId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
PackageAmount = Annotated[int, Field(strict=True, ge=0, le=2_147_483_647)]


class PackageTerms(BaseModel):
    """套餐目录中的流量额度、通话额度和有效周期。"""
    data_quota_gb: float | None = None
    call_quota_minutes: int | None = None
    validity_days: int | None = None
    validity_months: int | None = None

    @classmethod
    def from_detail(cls, detail: str, package_type: str) -> Self:
        """提取当前运营商套餐说明中明确标注的额度和周期。"""
        data = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*GB\s*流量", detail, re.IGNORECASE)
        calls = re.search(r"([0-9]+)\s*分钟\s*通话", detail)
        days = re.search(r"有效期\s*([1-9][0-9]*)\s*天", detail)
        data_quota = float(data[1]) if data else None
        call_quota = int(calls[1]) if calls else None
        return cls(
            data_quota_gb=0 if data_quota is None and package_type == "roaming_voice" else data_quota,
            call_quota_minutes=0 if call_quota is None and package_type == "roaming_data" else call_quota,
            validity_days=int(days[1]) if days else None,
            validity_months=1 if days is None and "每月" in detail else None,
        )


class DataUsage(BaseModel):
    used_gb: float = Field(ge=0)
    total_gb: float | None = Field(ge=0)


class CallUsage(BaseModel):
    used_minutes: int = Field(ge=0)
    total_minutes: int | None = Field(ge=0)


class PackageValidity(BaseModel):
    starts_at: datetime
    expires_at: datetime | None


class PackageStatus(BaseModel):
    """账户已办理套餐的使用量和起止时间。"""
    data_usage: DataUsage
    call_usage: CallUsage
    validity: PackageValidity


class PackageRead(BaseModel):
    """运营商套餐详情。"""
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    package_id: str
    package_detail: str
    supported_regions: list[str]
    package_price: int
    package_type: str
    terms: PackageTerms | None = None

    @model_validator(mode="after")
    def fill_terms(self) -> Self:
        if self.terms is None:
            self.terms = PackageTerms.from_detail(self.package_detail, self.package_type)
        return self


class PackageChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    package_id: PackageId
    previous_package_id: PackageId | None
    amount: PackageAmount
    idempotency_key: str = Field(min_length=1, max_length=100)


class PackageChangeRead(PackageChangeRequest):
    model_config = ConfigDict(from_attributes=True)

    phone_number: str
    balance: int = Field(ge=0)
    status: Literal["succeeded", "insufficient_balance"]
    package_status: PackageStatus | None = None
