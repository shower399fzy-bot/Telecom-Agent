from app.db.models import Conversation, Ticket
from app.schemas.ticket import TicketCreate, TicketRead
from app.services.base import BaseService, RecordNotFoundError


class TicketService(BaseService):
    async def create_ticket(self, body: TicketCreate) -> TicketRead:
        """创建工单，返回包含工单 ID、初始状态和创建时间的记录。"""
        async with self._sessions.begin() as session:
            conversation_id = body.conversation_id
            if conversation_id is None:
                conversation = Conversation()
                session.add(conversation)
                await session.flush()
                conversation_id = conversation.id
            elif await session.get(Conversation, conversation_id) is None:
                raise RecordNotFoundError(f"会话 {conversation_id} 不存在")
            ticket = Ticket(title=body.title, line_id=body.line_id, conversation_id=conversation_id)
            session.add(ticket)
            await session.flush()
            return TicketRead.model_validate(ticket)

    async def get_ticket(self, ticket_id: int) -> TicketRead:
        """按 ID 查询工单，找不到时抛出 RecordNotFoundError。"""
        async with self._sessions() as session:
            ticket = await session.get(Ticket, ticket_id)
            if ticket is None:
                raise RecordNotFoundError(f"工单 {ticket_id} 不存在")
            return TicketRead.model_validate(ticket)

    async def update_status(self, ticket_id: int, status: str) -> TicketRead:
        """锁定工单并更新状态，返回更新后的工单。状态为空白或超过 32 个字符时抛出 ValueError。"""
        if not status.strip() or len(status) > 32:
            raise ValueError("工单状态必须为 1 至 32 个字符")
        async with self._sessions.begin() as session:
            ticket = await session.get(Ticket, ticket_id, with_for_update=True)
            if ticket is None:
                raise RecordNotFoundError(f"工单 {ticket_id} 不存在")
            ticket.status = status
            return TicketRead.model_validate(ticket)
