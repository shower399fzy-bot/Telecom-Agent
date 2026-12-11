
"""操作记录业务。"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.operator.db.models import MockOperation
from app.operator.services.base import BaseService
from app.operator.services.errors import OperationNotFoundError


class OperationService(BaseService):

    async def find_by_key(self, session: AsyncSession, idempotency_key: str) -> MockOperation | None:
        """在指定 Session 中通过幂等键查询操作记录"""
        statement = select(MockOperation).where(MockOperation.idempotency_key == idempotency_key)
        return await session.scalar(statement)

    async def get_operation(self, operation_id: str) -> dict:
        """通过操作 ID 查询操作记录"""
        async with self.read_session() as session:
            operation = await session.get(MockOperation, operation_id)

        if operation is None:
            raise OperationNotFoundError(operation_id)

        return self.to_result(operation)

    async def get_operation_by_key(self, idempotency_key: str) -> dict:
        """通过幂等键查询操作记录"""
        async with self.read_session() as session:
            operation = await self.find_by_key(session, idempotency_key)

        if operation is None:
            raise OperationNotFoundError(idempotency_key)

        return self.to_result(operation)

    @staticmethod
    def to_result(operation: MockOperation) -> dict:
        """将操作记录转换为响应字典"""
        return {
            "operation_id": operation.operation_id,
            "line_id": operation.line_id,
            "type": operation.operation_type,
            "status": operation.status,
            "created_at": operation.created_at,
            "idempotency_key": operation.idempotency_key,
        }
