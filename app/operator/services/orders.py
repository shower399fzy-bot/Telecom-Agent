
"""充值记录业务。"""

from sqlalchemy import select

from app.operator.db.models import MockAccount, MockRechargeOrder
from app.operator.services.base import BaseService
from app.operator.services.errors import AccountNotFoundError, OrderNotFoundError


class OrderService(BaseService):

    async def get_order_by_id(self, recharge_id: str) -> MockRechargeOrder:
        """通过充值 ID 查询充值记录"""
        async with self.read_session() as session:
            order = await session.get(MockRechargeOrder, recharge_id)

        if order is None:
            raise OrderNotFoundError(recharge_id)

        return order

    async def get_order_by_key(self, idempotency_key: str) -> MockRechargeOrder:
        """通过幂等键查询充值记录"""
        statement = select(MockRechargeOrder).where(MockRechargeOrder.idempotency_key == idempotency_key)

        async with self.read_session() as session:
            order = await session.scalar(statement)

        if order is None:
            raise OrderNotFoundError(idempotency_key)

        return order

    async def list_orders_by_phone_number(self, phone_number: str) -> list[MockRechargeOrder]:
        """通过手机号查询账户的全部充值记录，按充值时间倒序返回"""
        async with self.read_session() as session:
            # 手机号是账户表主键，先查询账户
            account = await session.get(MockAccount, phone_number)
            if account is None:
                raise AccountNotFoundError(phone_number)

            # 充值记录通过 account_line_id 关联账户的 line_id
            statement = (
                select(MockRechargeOrder)
                .where(MockRechargeOrder.account_line_id == account.line_id)
                .order_by(MockRechargeOrder.created_at.desc(), MockRechargeOrder.recharge_id.desc())
            )

            result = await session.scalars(statement)
            return list(result.all())
