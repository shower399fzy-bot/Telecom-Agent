from sqlalchemy import select

from app.db.models import Approval, Evidence, Ticket, now
from app.schemas.approval import ApprovalCreate, ApprovalRead, ApprovalReview
from app.services.base import BaseService, RecordNotFoundError, StateConflictError


class ApprovalService(BaseService):
    async def request_approval(self, ticket_id: int, body: ApprovalCreate) -> ApprovalRead:
        """根据本工单的证据创建待审批记录。找不到工单或其下的指定证据时抛出 RecordNotFoundError。"""
        async with self._sessions.begin() as session:
            if await session.get(Ticket, ticket_id) is None:
                raise RecordNotFoundError(f"工单 {ticket_id} 不存在")
            evidence = await session.get(Evidence, body.evidence_id)
            if evidence is None or evidence.ticket_id != ticket_id:
                raise RecordNotFoundError("该工单下找不到指定证据")
            record = Approval(ticket_id=ticket_id, **body.model_dump())
            session.add(record)
            await session.flush()
            return ApprovalRead.model_validate(record)

    async def list_by_ticket(self, ticket_id: int) -> list[ApprovalRead]:
        """按 ID 升序返回工单的审批列表。没有记录时返回空列表，工单不存在时抛出 RecordNotFoundError。"""
        async with self._sessions() as session:
            if await session.get(Ticket, ticket_id) is None:
                raise RecordNotFoundError(f"工单 {ticket_id} 不存在")
            statement = select(Approval).where(Approval.ticket_id == ticket_id).order_by(Approval.id)
            records = await session.scalars(statement)
            return [ApprovalRead.model_validate(record) for record in records]

    async def review(self, approval_id: int, body: ApprovalReview, *, reviewed_by: str) -> ApprovalRead:
        """记录审批决定、审批人、时间和意见。重复处理同一审批时抛出 StateConflictError。"""
        if not reviewed_by.strip() or len(reviewed_by) > 64:
            raise ValueError("审批人员标识必须为 1 至 64 个字符")
        async with self._sessions.begin() as session:
            approval = await session.get(Approval, approval_id, with_for_update=True)
            if approval is None:
                raise RecordNotFoundError(f"审批 {approval_id} 不存在")
            if approval.status != "pending":
                raise StateConflictError("该审批已处理")
            approval.status = body.decision
            approval.review_comment = body.review_comment
            approval.reviewed_by = reviewed_by
            approval.reviewed_at = now()
            return ApprovalRead.model_validate(approval)
