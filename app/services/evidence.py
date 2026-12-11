from sqlalchemy import select

from app.db.models import Evidence, Ticket
from app.schemas.evidence import EvidenceCreate, EvidenceRead
from app.services.base import BaseService, RecordNotFoundError


class EvidenceService(BaseService):
    async def add_evidence(self, ticket_id: int, body: EvidenceCreate) -> EvidenceRead:
        """为已有工单保存证据来源、类型和查询结果，返回新建的证据记录。"""
        async with self._sessions.begin() as session:
            if await session.get(Ticket, ticket_id) is None:
                raise RecordNotFoundError(f"工单 {ticket_id} 不存在")
            record = Evidence(ticket_id=ticket_id, **body.model_dump())
            session.add(record)
            await session.flush()
            return EvidenceRead.model_validate(record)

    async def list_by_ticket(self, ticket_id: int) -> list[EvidenceRead]:
        """按 ID 升序返回工单的证据列表。没有记录时返回空列表，工单不存在时抛出 RecordNotFoundError。"""
        async with self._sessions() as session:
            if await session.get(Ticket, ticket_id) is None:
                raise RecordNotFoundError(f"工单 {ticket_id} 不存在")
            statement = select(Evidence).where(Evidence.ticket_id == ticket_id).order_by(Evidence.id)
            records = await session.scalars(statement)
            return [EvidenceRead.model_validate(record) for record in records]
