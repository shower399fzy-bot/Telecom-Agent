from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.operator.db.models import MockLine, MockOperation
from app.operator.services.base import BaseService
from app.operator.services.errors import IdempotencyConflictError, LineNotFoundError
from app.operator.services.operations import OperationService


class LineService(BaseService):
    async def get_line(self, line_id: str) -> MockLine:
        async with self.read_session() as session:
            line = await session.get(MockLine, line_id)

        if line is None:
            raise LineNotFoundError(line_id)

        return line
    
    async def get_line_by_phone_number(self, phone_number: str) -> MockLine:
        async with self.read_session() as session:
            line = await session.scalar(select(MockLine).where(MockLine.phone_number == phone_number))
        if line is None:
            raise LineNotFoundError(phone_number)
        return line

    async def enable_roaming(self, line_id: str, idempotency_key: str) -> dict:
        return await self._set_roaming(line_id, idempotency_key, enabled=True)

    async def disable_roaming(self, line_id: str, idempotency_key: str) -> dict:
        return await self._set_roaming(line_id, idempotency_key, enabled=False)

    async def _set_roaming(self, line_id: str, idempotency_key: str, *, enabled: bool) -> dict:
        operation_type = "enable_roaming" if enabled else "disable_roaming"
        operations = OperationService(self._session_factory)

        try:
            async with self.transaction() as session:
                # 锁住这条线路，让开通和关闭请求依次处理。
                line = await session.get(MockLine, line_id, with_for_update=True)
                if line is None:
                    raise LineNotFoundError(line_id)

                existing = await operations.find_by_key(session, idempotency_key)
                if existing is not None:
                    return self._replay_result(existing, line_id, operation_type)

                line.roaming_enabled = enabled

                operation = MockOperation(
                    operation_id=uuid4().hex,
                    idempotency_key=idempotency_key,
                    line_id=line_id,
                    operation_type=operation_type,
                    status="succeeded",
                )
                session.add(operation)
                await session.flush()  # 写入默认的创建时间后再生成响应。

                result = operations.to_result(operation)

            # 退出事务后，线路状态和操作记录都已提交。
            return result

        except IntegrityError as error:
            # 两个请求可能锁住不同线路，却同时使用了同一个幂等键。
            # MySQL 的唯一约束会让其中一个事务收到 1062 并回滚。
            if error.orig.args[:1] != (1062,):
                raise

            async with self.read_session() as session:
                existing = await operations.find_by_key(session, idempotency_key)
                if existing is None:
                    raise  # 其他唯一键冲突，保留原始异常
                return self._replay_result(existing, line_id, operation_type)

    @staticmethod
    def _replay_result(operation: MockOperation, line_id: str, operation_type: str) -> dict:
        if operation.line_id != line_id or operation.operation_type != operation_type:
            raise IdempotencyConflictError("该幂等键已用于其他线路或其他操作")

        return OperationService.to_result(operation)

