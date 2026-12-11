from sqlalchemy import select

from app.db.models import Conversation, Message, Ticket
from app.schemas.message import MessageCreate, MessageRead
from app.services.base import BaseService, RecordNotFoundError


class MessageService(BaseService):
    async def add_message(self, ticket_id: int, body: MessageCreate, *, role: str = "user", source: str = "customer") -> MessageRead:
        """向已有工单追加消息并返回记录。role 表示对话角色，source 表示业务来源。"""
        if any(not value.strip() or len(value) > 32 for value in (role, source)):
            raise ValueError("消息角色和来源必须为 1 至 32 个字符")
        async with self._sessions.begin() as session:
            ticket = await session.get(Ticket, ticket_id)
            if ticket is None:
                raise RecordNotFoundError(f"工单 {ticket_id} 不存在")
            record = Message(conversation_id=ticket.conversation_id, ticket_id=ticket_id,
                             role=role, source=source, **body.model_dump())
            session.add(record)
            await session.flush()
            return MessageRead.model_validate(record)

    async def add_to_conversation(self, conversation_id: int, body: MessageCreate, *,
                                  role: str = "user", source: str = "customer") -> MessageRead:
        """保存会话中的消息，客户可在尚未建单时开始聊天。"""
        if any(not value.strip() or len(value) > 32 for value in (role, source)):
            raise ValueError("消息角色和来源必须为 1 至 32 个字符")
        async with self._sessions.begin() as session:
            if await session.get(Conversation, conversation_id) is None:
                raise RecordNotFoundError(f"会话 {conversation_id} 不存在")
            record = Message(conversation_id=conversation_id, role=role, source=source, content=body.content)
            session.add(record)
            await session.flush()
            return MessageRead.model_validate(record)

    async def list_by_conversation(self, conversation_id: int) -> list[MessageRead]:
        """按消息 ID 返回整段聊天，包括建单前的消息。"""
        async with self._sessions() as session:
            if await session.get(Conversation, conversation_id) is None:
                raise RecordNotFoundError(f"会话 {conversation_id} 不存在")
            statement = select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id)
            return [MessageRead.model_validate(record) for record in await session.scalars(statement)]

    async def list_by_ticket(self, ticket_id: int) -> list[MessageRead]:
        """按 ID 升序返回工单的消息列表。没有记录时返回空列表，工单不存在时抛出 RecordNotFoundError。"""
        async with self._sessions() as session:
            if await session.get(Ticket, ticket_id) is None:
                raise RecordNotFoundError(f"工单 {ticket_id} 不存在")
            statement = select(Message).where(Message.ticket_id == ticket_id).order_by(Message.id)
            records = await session.scalars(statement)
            return [MessageRead.model_validate(record) for record in records]
