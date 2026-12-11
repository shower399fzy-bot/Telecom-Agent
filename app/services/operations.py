from uuid import uuid4

from sqlalchemy import select

from app.db.models import Approval, Operation, Ticket
from app.schemas.operation import OperationRead
from app.services.base import BaseService, RecordNotFoundError, StateConflictError


class OperationService(BaseService):
    async def prepare_operation(self, approval_id: int) -> OperationRead:
        """为已通过的审批准备操作记录。同一审批重试时返回原记录及其幂等键。"""
        async with self._sessions.begin() as session:
            approval = await session.get(Approval, approval_id, with_for_update=True)
            if approval is None:
                raise RecordNotFoundError(f"审批 {approval_id} 不存在")
            if approval.status != "approved":
                raise StateConflictError("操作需要已通过的审批")
            existing = await session.scalar(select(Operation).where(Operation.approval_id == approval_id))
            if existing is not None:
                return OperationRead.model_validate(existing)
            record = Operation(
                ticket_id=approval.ticket_id,
                approval_id=approval.id,
                action=approval.action,
                parameters=approval.parameters,
                idempotency_key=uuid4().hex,
            )
            session.add(record)
            await session.flush()
            return OperationRead.model_validate(record)

    async def list_by_ticket(self, ticket_id: int) -> list[OperationRead]:
        """按 ID 升序返回工单的操作列表。没有记录时返回空列表，工单不存在时抛出 RecordNotFoundError。"""
        async with self._sessions() as session:
            if await session.get(Ticket, ticket_id) is None:
                raise RecordNotFoundError(f"工单 {ticket_id} 不存在")
            statement = select(Operation).where(Operation.ticket_id == ticket_id).order_by(Operation.id)
            records = await session.scalars(statement)
            return [OperationRead.model_validate(record) for record in records]

    async def record_outcome(
        self, operation_id: int, *, result: dict | None = None,
        external_operation_id: str | None = None, error_message: str | None = None,
    ) -> OperationRead:
        """登记已确认的执行结果。成功时传 result，失败时传 error_message。重复登记相同结果会返回原记录，结果冲突时抛出 StateConflictError。"""
        if (result is None) == (error_message is None):
            raise ValueError("请提供操作结果或失败原因中的一项")
        async with self._sessions.begin() as session:
            operation = await session.get(Operation, operation_id, with_for_update=True)
            if operation is None:
                raise RecordNotFoundError(f"操作 {operation_id} 不存在")
            if operation.status != "pending":
                if (operation.result, operation.external_operation_id, operation.error_message) == (
                    result, external_operation_id, error_message,
                ):
                    return OperationRead.model_validate(operation)
                raise StateConflictError("该操作已记录其他结果")
            operation.status = "succeeded" if error_message is None else "failed"
            operation.result = result
            operation.external_operation_id = external_operation_id
            operation.error_message = error_message
            await session.flush()
            await session.refresh(operation)
            return OperationRead.model_validate(operation)
