
"""账户业务。"""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.operator.db.models import MockAccount, MockRechargeOrder
from app.operator.services.base import BaseService
from app.operator.services.errors import AccountNotFoundError, IdempotencyConflictError


class AccountService(BaseService):

    async def get_account_by_lineid(self, line_id: str) -> MockAccount:
        """通过线路 ID 查询账户"""
        async with self.read_session() as session:
            account = await session.scalar(select(MockAccount).where(MockAccount.line_id == line_id))

        if account is None:
            raise AccountNotFoundError(line_id)

        return account

    async def get_account_by_phone_number(self, phone_number: str) -> MockAccount:
        """通过手机号查询账户"""
        async with self.read_session() as session:
            account = await session.get(MockAccount, phone_number)

        if account is None:
            raise AccountNotFoundError(phone_number)

        return account

    async def recharge(self, phone_number: str, amount: int, idempotency_key: str) -> MockRechargeOrder:
        """账户充值，支持事务、并发控制和幂等"""
        if type(amount) is not int or amount <= 0:
            raise ValueError("充值金额必须是正整数，单位为元")
        if not 1 <= len(idempotency_key) <= 100:
            raise ValueError("幂等键长度必须为 1～100 个字符")

        lookup = select(MockRechargeOrder).where(MockRechargeOrder.idempotency_key == idempotency_key)

        try:
            async with self.transaction() as session:
                # 锁定账户，避免并发充值导致余额更新丢失
                account = await session.get(MockAccount, phone_number, with_for_update=True)
                if account is None:
                    raise AccountNotFoundError(phone_number)

                line_id = account.line_id

                # 幂等键已存在：检查账户和金额是否一致，避免重复充值
                existing = await session.scalar(lookup)
                if existing is not None:
                    return self._replay(existing, line_id, amount)

                # 检查余额是否超过 MySQL 有符号 INT 上限
                if account.balance + amount > 2_147_483_647:
                    raise ValueError("充值后余额超过账户上限")

                # 更新余额并写入充值成功记录，二者在同一事务中提交
                account.balance += amount
                order = MockRechargeOrder(account_line_id=line_id, amount=amount, idempotency_key=idempotency_key, status="succeeded")
                session.add(order)

            return order

        except IntegrityError as error:
            # 并发请求使用相同幂等键时，唯一约束可能触发 1062 错误
            if error.orig.args[:1] != (1062,):
                raise

            # 事务回滚后重新查询已提交的充值记录
            async with self.read_session() as session:
                existing = await session.scalar(lookup)
                if existing is None:
                    raise

                account = await session.get(MockAccount, phone_number)
                if account is None:
                    raise AccountNotFoundError(phone_number)

                return self._replay(existing, account.line_id, amount)

    @staticmethod
    def _replay(order: MockRechargeOrder, line_id: str, amount: int) -> MockRechargeOrder:
        """校验幂等请求，返回已有充值记录"""
        if order.account_line_id != line_id or order.amount != amount:
            raise IdempotencyConflictError("该幂等键已用于其他账户或充值金额")
        return order
