from calendar import monthrange
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.operator.db.models import CHINA_TIMEZONE, MockAccount, MockPackage, MockPackageChange
from app.operator.schemas.package import CallUsage, DataUsage, PackageChangeRequest, PackageStatus, PackageTerms, PackageValidity
from app.operator.services.base import BaseService
from app.operator.services.errors import AccountNotFoundError, PackageChangeConflictError, PackageNotFoundError


class PackageService(BaseService):
    async def list_packages(self) -> list[MockPackage]:
        """按套餐编号列出运营商的全部套餐。"""
        async with self.read_session() as session:
            result = await session.scalars(select(MockPackage).order_by(MockPackage.package_id))
            return list(result.all())

    async def get_package(self, package_id: str) -> MockPackage:
        """按套餐编号读取运营商的套餐资料。"""
        async with self.read_session() as session:
            package = await session.get(MockPackage, package_id)
        if package is None:
            raise PackageNotFoundError(package_id)
        return package

    async def get_change(self, idempotency_key: str) -> MockPackageChange | None:
        async with self.read_session() as session:
            return await session.get(MockPackageChange, idempotency_key)

    async def change_package(self, phone_number: str, request: PackageChangeRequest) -> MockPackageChange:
        try:
            async with self.transaction() as session:
                # 与充值使用同一账户行锁，防止并发修改余额。
                account = await session.get(MockAccount, phone_number, with_for_update=True)
                if account is None:
                    raise AccountNotFoundError(phone_number)

                existing = await session.get(MockPackageChange, request.idempotency_key)
                if existing is not None:
                    return self._replay(existing, phone_number, request)

                package = await session.get(MockPackage, request.package_id, with_for_update={"read": True})
                if package is None:
                    raise PackageNotFoundError(request.package_id)
                if account.package_id == package.package_id:
                    raise PackageChangeConflictError("账户已办理该套餐")
                if account.package_id != request.previous_package_id or package.package_price != request.amount:
                    raise PackageChangeConflictError("当前套餐或办理价格已变更，请重新选择并确认")

                status = "insufficient_balance"
                package_status = None
                if account.balance >= request.amount:
                    package_status = self._initial_status(package).model_dump(mode="json")
                    account.balance -= request.amount
                    account.package_id = package.package_id
                    account.package_status = package_status
                    status = "succeeded"

                result = MockPackageChange(
                    idempotency_key=request.idempotency_key, phone_number=phone_number,
                    previous_package_id=request.previous_package_id, package_id=package.package_id,
                    amount=request.amount, balance=account.balance, status=status, package_status=package_status,
                )
                session.add(result)
            return result
        except IntegrityError:
            existing = await self.get_change(request.idempotency_key)
            if existing is None:
                raise
            return self._replay(existing, phone_number, request)

    @staticmethod
    def _initial_status(package: MockPackage) -> PackageStatus:
        terms = PackageTerms.from_detail(package.package_detail, package.package_type)
        starts_at = datetime.now(CHINA_TIMEZONE).replace(microsecond=0)
        expires_at = None
        if terms.validity_days is not None:
            expires_at = starts_at + timedelta(days=terms.validity_days)
        elif terms.validity_months is not None:
            year, month = divmod(starts_at.month - 1 + terms.validity_months, 12)
            year += starts_at.year
            month += 1
            day = min(starts_at.day, monthrange(year, month)[1])
            expires_at = starts_at.replace(year=year, month=month, day=day)

        return PackageStatus(
            data_usage=DataUsage(used_gb=0, total_gb=terms.data_quota_gb),
            call_usage=CallUsage(used_minutes=0, total_minutes=terms.call_quota_minutes),
            validity=PackageValidity(starts_at=starts_at, expires_at=expires_at),
        )

    @staticmethod
    def _replay(
        change: MockPackageChange, phone_number: str, request: PackageChangeRequest,
    ) -> MockPackageChange:
        if (change.phone_number, change.package_id, change.previous_package_id, change.amount) != (
            phone_number, request.package_id, request.previous_package_id, request.amount,
        ):
            raise PackageChangeConflictError("该确认编号已用于其他套餐请求")
        return change
