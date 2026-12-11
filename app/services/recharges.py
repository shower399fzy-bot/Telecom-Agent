from uuid import uuid4

import httpx
from sqlalchemy import select

from app.adapters.telecom import TelecomClient
from app.db.models import RechargeIntent, now
from app.operator.schemas.order import OrderRead
from app.schemas.recharge import RechargeAwaitingConfirmation, RechargeConfirmation, RechargeResult

from .base import BaseService, RecordNotFoundError, StateConflictError


class RechargeService(BaseService):
    async def prepare(self, conversation_id: int, phone_number: str, amount: int) -> RechargeConfirmation:
        """锁定本次充值的号码和金额，返回待确认编号。"""
        quote = RechargeConfirmation(confirmation_id=uuid4().hex, phone_tail=phone_number[-4:], amount=amount)
        async with self._sessions.begin() as session:
            session.add(RechargeIntent(
                id=quote.confirmation_id, conversation_id=conversation_id, phone_number=phone_number, amount=amount
            ))
        return quote

    async def get_status(
        self, conversation_id: int, phone_number: str, confirmation_id: str | None = None
    ) -> RechargeResult | RechargeAwaitingConfirmation:
        """查询当前用户在本会话的充值状态。"""
        statement = select(RechargeIntent).where(
            RechargeIntent.conversation_id == conversation_id, RechargeIntent.phone_number == phone_number
        )
        if confirmation_id is not None:
            statement = statement.where(RechargeIntent.id == confirmation_id)
        else:
            # 未确认的记录没有确认时间，优先检查是否存在多笔可能匹配的请求。
            statement = statement.order_by(
                RechargeIntent.confirmed_at.is_not(None), RechargeIntent.confirmed_at.desc()
            ).limit(2)
        async with self._sessions() as session:
            intents = (await session.scalars(statement)).all()

        if not intents:
            raise RecordNotFoundError("当前会话下找不到该充值请求")
        intent = intents[0]
        if len(intents) > 1 and (intent.confirmed_at is None or intent.confirmed_at == intents[1].confirmed_at):
            raise StateConflictError("本会话有多笔可能匹配的充值，请提供要查询的确认编号")
        if intent.result is not None:
            return RechargeResult.model_validate(intent.result)
        if intent.confirmed_at is None:
            return RechargeAwaitingConfirmation(
                confirmation_id=intent.id, phone_tail=phone_number[-4:], amount=intent.amount
            )

        client = TelecomClient()
        try:
            order = await self._lookup(client, intent.id)
        except (httpx.HTTPError, ValueError):
            order = None
        finally:
            await client.close()
        result = self._order_result(order, intent.amount, intent.id)
        if result.status in {"succeeded", "failed"}:
            return await self._remember_result(result)
        return result

    async def confirm(self, conversation_id: int, phone_number: str, confirmation_id: str) -> RechargeResult:
        async with self._sessions.begin() as session:
            intent = await session.get(RechargeIntent, confirmation_id, with_for_update=True)
            if intent is None or intent.conversation_id != conversation_id or intent.phone_number != phone_number:
                raise RecordNotFoundError("当前会话下找不到该充值请求")
            if intent.result is not None:
                return RechargeResult.model_validate(intent.result)
            retry = intent.confirmed_at is not None
            if not retry:
                intent.confirmed_at = now()
            amount = intent.amount

        result = await self._execute(phone_number, amount, confirmation_id, retry=retry)
        return await self._remember_result(result)

    async def _remember_result(self, result: RechargeResult) -> RechargeResult:
        async with self._sessions.begin() as session:
            intent = await session.get(RechargeIntent, result.confirmation_id, with_for_update=True)
            if intent is None:
                raise RecordNotFoundError("当前会话下找不到该充值请求")
            if intent.result is not None:
                return RechargeResult.model_validate(intent.result)
            if result.status in {"succeeded", "failed"}:
                intent.result = result.model_dump(mode="json")
        return result

    @staticmethod
    async def _lookup(client: TelecomClient, confirmation_id: str) -> OrderRead | None:
        try:
            raw_order = await client.get_order_by_key(confirmation_id)
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 404:
                return None
            raise
        return OrderRead.model_validate(raw_order)

    async def _execute(self, phone_number: str, amount: int, confirmation_id: str, *, retry: bool) -> RechargeResult:
        client = TelecomClient()
        try:
            order = await self._lookup(client, confirmation_id) if retry else None
            if order is None:
                try:
                    raw_order = await client.create_recharge_order(phone_number, amount, confirmation_id)
                    order = OrderRead.model_validate(raw_order)
                except httpx.HTTPStatusError as error:
                    if error.response.status_code in {400, 404, 409, 422}:
                        return RechargeResult(
                            confirmation_id=confirmation_id, amount=amount, status="failed",
                            message=f"运营商拒绝该充值请求（HTTP {error.response.status_code}）。",
                        )
                    order = await self._lookup(client, confirmation_id)
                except (httpx.RequestError, ValueError):
                    # 请求可能已经到达运营商，先用原幂等键核实。
                    order = await self._lookup(client, confirmation_id)
        except (httpx.HTTPError, ValueError):
            order = None
        finally:
            await client.close()

        return self._order_result(order, amount, confirmation_id)

    @staticmethod
    def _order_result(order: OrderRead | None, amount: int, confirmation_id: str) -> RechargeResult:
        if order is None or order.amount != amount or order.idempotency_key != confirmation_id:
            return RechargeResult(
                confirmation_id=confirmation_id, amount=amount, status="unknown",
                message="暂时无法确认充值结果，请用同一个确认编号重试查询。",
            )

        message = {"pending": "充值仍在处理中。", "succeeded": "充值成功。", "failed": "充值失败。"}[order.status]
        return RechargeResult(
            confirmation_id=confirmation_id, amount=amount, status=order.status,
            recharge_id=order.recharge_id, message=message,
        )
