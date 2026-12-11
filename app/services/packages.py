from uuid import uuid4

import httpx
from sqlalchemy import select

from app.adapters.telecom import TelecomClient
from app.db.models import PackageIntent, now
from app.operator.schemas.account import AccountRead
from app.operator.schemas.package import PackageChangeRead, PackageId, PackageRead
from app.schemas.package import PackageConfirmation, PackagePreparation, PackageResult

from .base import BaseService, RecordNotFoundError


class PackageService(BaseService):
    @staticmethod
    def _intents(conversation_id: int, phone_number: str):
        return select(PackageIntent).where(
            PackageIntent.conversation_id == conversation_id, PackageIntent.phone_number == phone_number,
        )

    async def _find_intent(
        self, conversation_id: int, phone_number: str, confirmation_id: str | None = None,
    ) -> PackageIntent:
        statement = self._intents(conversation_id, phone_number)
        if confirmation_id is None:
            statement = statement.order_by(PackageIntent.id.desc()).limit(1)
        else:
            statement = statement.where(PackageIntent.confirmation_id == confirmation_id)
        async with self._sessions() as session:
            intent = await session.scalar(statement)
        if intent is None:
            raise RecordNotFoundError("当前会话下找不到该套餐请求")
        return intent

    @staticmethod
    def _confirmation(intent: PackageIntent) -> PackageConfirmation:
        return PackageConfirmation(
            confirmation_id=intent.confirmation_id, phone_tail=intent.phone_number[-4:],
            previous_package_id=intent.previous_package_id, package_id=intent.package_id, amount=intent.amount,
        )

    async def package_waiting_for_recharge(self, conversation_id: int, phone_number: str) -> str | None:
        try:
            intent = await self._find_intent(conversation_id, phone_number)
        except RecordNotFoundError:
            return None
        if intent.result and intent.result.get("status") == "insufficient_balance":
            return intent.package_id
        return None

    async def prepare(
        self, conversation_id: int, phone_number: str, package_id: PackageId | None = None,
    ) -> PackagePreparation:
        """核对账户和标价。续办时沿用原套餐，生成新的确认编号。"""
        continuing = package_id is None
        if continuing:
            intent = await self._find_intent(conversation_id, phone_number)
            if not intent.result or intent.result["status"] != "insufficient_balance":
                return PackagePreparation(message="最近一笔套餐请求无需续办，可以先查询办理状态。")
            package_id = intent.package_id

        client = TelecomClient()
        try:
            account = AccountRead.model_validate(await client.get_account_by_id(phone_number))
            package = PackageRead.model_validate(await client.get_package(package_id))
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 404:
                return PackagePreparation(message="未查到账户或所选套餐，请核对后再办理。")
            return PackagePreparation(message="暂时无法核实账户或套餐，请稍后再试。")
        except (httpx.RequestError, ValueError):
            return PackagePreparation(message="暂时无法核实账户或套餐，请稍后再试。")
        finally:
            await client.close()

        if account.phone_number != phone_number or package.package_price < 0:
            return PackagePreparation(message="暂时无法核实账户或套餐价格，请稍后再试。")
        if account.package_id == package.package_id:
            return PackagePreparation(message=f"当前账户已办理套餐 {package.package_id}，无需重复办理。")
        if continuing and account.balance < package.package_price:
            shortfall = package.package_price - account.balance
            return PackagePreparation(message=f"当前余额 {account.balance} 元，还差 {shortfall} 元。需要先充值吗？")

        intent = PackageIntent(
            confirmation_id=uuid4().hex, conversation_id=conversation_id, phone_number=phone_number,
            package_id=package.package_id, previous_package_id=account.package_id, amount=package.package_price,
        )
        confirmation = self._confirmation(intent)
        async with self._sessions.begin() as session:
            session.add(intent)
        return PackagePreparation(
            message=(
                f"请确认办理套餐 {confirmation.package_id}（{package.package_detail}），"
                f"本次扣款 {confirmation.amount} 元。尚未提交办理。"
            ),
            confirmation=confirmation,
        )

    async def get_status(
        self, conversation_id: int, phone_number: str, confirmation_id: str | None = None,
    ) -> PackageResult:
        intent = await self._find_intent(conversation_id, phone_number, confirmation_id)
        if intent.result is not None:
            return PackageResult.model_validate(intent.result)
        confirmation = self._confirmation(intent)
        if intent.confirmed_at is None:
            return PackageResult(
                **confirmation.model_dump(), status="awaiting_confirmation", message="套餐请求待确认，尚未提交给运营商。",
            )

        client = TelecomClient()
        try:
            result = await self._lookup(client, phone_number, confirmation)
        finally:
            await client.close()
        return await self._save_result(intent.id, result)

    async def confirm(self, conversation_id: int, phone_number: str, confirmation_id: str) -> PackageResult:
        statement = self._intents(conversation_id, phone_number).where(
            PackageIntent.confirmation_id == confirmation_id,
        ).with_for_update()
        async with self._sessions.begin() as session:
            intent = await session.scalar(statement)
            if intent is None:
                raise RecordNotFoundError("当前会话下找不到该套餐请求")
            if intent.result is not None:
                return PackageResult.model_validate(intent.result)
            if intent.confirmed_at is None:
                intent.confirmed_at = now()
            confirmation = self._confirmation(intent)
            intent_id = intent.id

        result = await self._submit(phone_number, confirmation)
        return await self._save_result(intent_id, result)

    async def _save_result(self, intent_id: int, result: PackageResult) -> PackageResult:
        if result.status == "unknown":
            return result
        async with self._sessions.begin() as session:
            intent = await session.get(PackageIntent, intent_id, with_for_update=True)
            if intent is None:
                raise RecordNotFoundError("当前会话下找不到该套餐请求")
            if intent.result is not None:
                return PackageResult.model_validate(intent.result)
            intent.result = result.model_dump(mode="json")
        return result

    async def _submit(self, phone_number: str, confirmation: PackageConfirmation) -> PackageResult:
        client = TelecomClient()
        try:
            raw = await client.change_package(
                phone_number, confirmation.package_id, confirmation.previous_package_id,
                confirmation.amount, confirmation.confirmation_id,
            )
            return self._result(phone_number, confirmation, PackageChangeRead.model_validate(raw))
        except httpx.HTTPStatusError as error:
            if error.response.status_code in {404, 409, 422}:
                return PackageResult(
                    **confirmation.model_dump(), status="failed",
                    message="运营商拒绝了套餐请求，请重新查询账户和套餐后再确认。",
                )
            return await self._lookup(client, phone_number, confirmation)
        except (httpx.RequestError, ValueError):
            return await self._lookup(client, phone_number, confirmation)
        finally:
            await client.close()

    async def _lookup(
        self, client: TelecomClient, phone_number: str, confirmation: PackageConfirmation,
    ) -> PackageResult:
        try:
            raw = await client.get_package_change(confirmation.confirmation_id)
            change = PackageChangeRead.model_validate(raw)
        except (httpx.HTTPError, ValueError):
            change = None
        return self._result(phone_number, confirmation, change)

    @staticmethod
    def _result(
        phone_number: str, confirmation: PackageConfirmation, change: PackageChangeRead | None,
    ) -> PackageResult:
        fields = confirmation.model_dump()
        if change is None or (change.phone_number, change.idempotency_key, change.package_id,
                              change.previous_package_id, change.amount) != (
            phone_number, confirmation.confirmation_id, confirmation.package_id,
            confirmation.previous_package_id, confirmation.amount,
        ):
            return PackageResult(**fields, status="unknown", message="暂时无法核实套餐办理结果，请保留确认编号稍后查询。")

        if change.status == "insufficient_balance":
            shortfall = change.amount - change.balance
            return PackageResult(
                **fields, status=change.status, balance=change.balance, shortfall=shortfall,
                message=f"当前余额 {change.balance} 元，办理套餐还差 {shortfall} 元。需要先充值吗？",
            )
        return PackageResult(
            **fields, status=change.status, balance=change.balance, package_status=change.package_status,
            message=f"套餐 {change.package_id} 已生效，已扣 {change.amount} 元，余额 {change.balance} 元。",
        )
