from uuid import uuid4

import httpx
from sqlalchemy import select

from app.adapters.telecom import TelecomClient
from app.db.models import RoamingIntent, now
from app.operator.schemas.line import LineRead
from app.operator.schemas.operation import OperationRead
from app.schemas.roaming import RoamingAwaitingConfirmation, RoamingConfirmation, RoamingPreparation, RoamingResult

from .base import BaseService, RecordNotFoundError, StateConflictError


class RoamingService(BaseService):
    async def prepare(self, conversation_id: int, phone_number: str, enabled: bool) -> RoamingPreparation:
        """查当前账号的线路状态，仅在需要变更时生成待确认记录。"""
        client = TelecomClient()
        try:
            line = await self._line(client, phone_number)
        except (httpx.HTTPError, ValueError):
            return RoamingPreparation(message="暂时无法核实当前账号的线路，尚未生成漫游变更请求。")
        finally:
            await client.close()

        action = "开通" if enabled else "关闭"
        if line.roaming_enabled == enabled:
            return RoamingPreparation(message=f"线路 {line.line_id} 已{action}国际漫游。")

        confirmation = RoamingConfirmation(confirmation_id=uuid4().hex, line_id=line.line_id, enabled=enabled)
        async with self._sessions.begin() as session:
            session.add(RoamingIntent(
                id=confirmation.confirmation_id, conversation_id=conversation_id, phone_number=phone_number,
                line_id=line.line_id, enabled=enabled,
            ))
        return RoamingPreparation(
            confirmation=confirmation, message=f"请确认为线路 {line.line_id} {action}国际漫游。尚未提交变更。",
        )

    async def get_status(
        self, conversation_id: int, phone_number: str, confirmation_id: str | None = None
    ) -> RoamingResult | RoamingAwaitingConfirmation:
        """查询当前账号在本会话的漫游办理状态。"""
        statement = select(RoamingIntent).where(
            RoamingIntent.conversation_id == conversation_id, RoamingIntent.phone_number == phone_number
        )
        if confirmation_id is not None:
            statement = statement.where(RoamingIntent.id == confirmation_id)
        else:
            # 有未确认的请求时先检查歧义，其余按确认时间从新到旧查询。
            statement = statement.order_by(
                RoamingIntent.confirmed_at.is_not(None), RoamingIntent.confirmed_at.desc()
            ).limit(2)
        async with self._sessions() as session:
            intents = (await session.scalars(statement)).all()

        if not intents:
            raise RecordNotFoundError("当前会话下找不到该漫游变更请求")
        intent = intents[0]
        if len(intents) > 1 and (intent.confirmed_at is None or intent.confirmed_at == intents[1].confirmed_at):
            raise StateConflictError("本会话有多笔可能匹配的漫游请求，请提供要查询的确认编号")
        if intent.result is not None:
            return RoamingResult.model_validate(intent.result)
        if intent.confirmed_at is None:
            return RoamingAwaitingConfirmation(confirmation_id=intent.id, line_id=intent.line_id, enabled=intent.enabled)

        change = RoamingConfirmation(confirmation_id=intent.id, line_id=intent.line_id, enabled=intent.enabled)
        client = TelecomClient()
        try:
            operation = await self._lookup(client, change.confirmation_id)
        except (httpx.HTTPError, ValueError):
            operation = None
        finally:
            await client.close()
        return self._operation_result(change, operation)

    async def confirm(self, conversation_id: int, phone_number: str, confirmation_id: str) -> RoamingResult:
        async with self._sessions.begin() as session:
            intent = await session.get(RoamingIntent, confirmation_id, with_for_update=True)
            if intent is None or intent.conversation_id != conversation_id or intent.phone_number != phone_number:
                raise RecordNotFoundError("当前会话下找不到该漫游变更请求")
            if intent.result is not None:
                return RoamingResult.model_validate(intent.result)
            retry = intent.confirmed_at is not None
            if not retry:
                intent.confirmed_at = now()
            change = RoamingConfirmation(confirmation_id=intent.id, line_id=intent.line_id, enabled=intent.enabled)

        result = await self._execute(phone_number, change, retry=retry)
        async with self._sessions.begin() as session:
            intent = await session.get(RoamingIntent, confirmation_id, with_for_update=True)
            if intent is None:
                raise RecordNotFoundError("当前会话下找不到该漫游变更请求")
            if intent.result is not None:
                return RoamingResult.model_validate(intent.result)
            if result.status in {"already_configured", "succeeded", "failed"}:
                intent.result = result.model_dump(mode="json")
        return result

    @staticmethod
    async def _line(client: TelecomClient, phone_number: str) -> LineRead:
        line = LineRead.model_validate(await client.get_line_by_phone_number(phone_number))
        if line.phone_number != phone_number or not 1 <= len(line.line_id) <= 64:
            raise ValueError("运营商返回的线路与当前账号不匹配")
        return line

    @staticmethod
    async def _lookup(client: TelecomClient, confirmation_id: str) -> OperationRead | None:
        try:
            raw_operation = await client.get_operation_by_key(confirmation_id)
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 404:
                return None
            raise
        return OperationRead.model_validate(raw_operation)

    async def _execute(self, phone_number: str, change: RoamingConfirmation, *, retry: bool) -> RoamingResult:
        key = change.confirmation_id
        action = "开通" if change.enabled else "关闭"
        client = TelecomClient()
        try:
            operation = await self._lookup(client, key) if retry else None
            if operation is None:
                line = await self._line(client, phone_number)
                if line.line_id != change.line_id:
                    return RoamingResult(
                        **change.model_dump(), status="failed", message="账号线路已变更，请重新发起办理。",
                    )
                if line.roaming_enabled == change.enabled:
                    return RoamingResult(
                        **change.model_dump(), status="already_configured", message=f"当前线路已{action}国际漫游。",
                    )

                submit = client.enable_roaming if change.enabled else client.disable_roaming
                try:
                    operation = OperationRead.model_validate(await submit(change.line_id, key))
                except httpx.HTTPStatusError as error:
                    if error.response.status_code in {400, 404, 409, 422}:
                        return RoamingResult(
                            **change.model_dump(), status="failed",
                            message=f"运营商拒绝该漫游变更（HTTP {error.response.status_code}）。",
                        )
                    operation = await self._lookup(client, key)
                except (httpx.RequestError, ValueError):
                    # 请求可能已提交，先用原幂等键核实结果。
                    operation = await self._lookup(client, key)
        except (httpx.HTTPError, ValueError):
            operation = None
        finally:
            await client.close()

        return self._operation_result(change, operation)

    @staticmethod
    def _operation_result(change: RoamingConfirmation, operation: OperationRead | None) -> RoamingResult:
        expected_type = "enable_roaming" if change.enabled else "disable_roaming"
        if operation is None or (operation.line_id, operation.type, operation.idempotency_key) != (
            change.line_id, expected_type, change.confirmation_id
        ):
            return RoamingResult(
                **change.model_dump(), status="unknown", message="暂时无法确认漫游办理结果，请保留确认编号，稍后查询。",
            )

        action = "开通" if change.enabled else "关闭"
        message = {
            "pending": "漫游变更仍在处理中。",
            "succeeded": f"已{action}国际漫游。",
            "failed": f"{action}国际漫游失败。",
        }[operation.status]
        return RoamingResult(
            **change.model_dump(), status=operation.status, operation_id=operation.operation_id, message=message,
        )
