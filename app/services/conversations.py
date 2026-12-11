from sqlalchemy import func, select

from app.db.models import Conversation, ConversationOwner, Message
from app.schemas.conversation import ConversationRead, ConversationSummary
from app.services.base import BaseService, RecordNotFoundError


class ConversationService(BaseService):
    async def create_conversation(self, *, phone_number: str | None = None) -> ConversationRead:
        """创建独立会话并返回其编号，供发送消息或关联工单。"""
        async with self._sessions.begin() as session:
            conversation = Conversation()
            session.add(conversation)
            await session.flush()
            if phone_number is not None:
                session.add(ConversationOwner(conversation_id=conversation.id, phone_number=phone_number))
            return ConversationRead.model_validate(conversation)

    async def list_conversations(self, phone_number: str) -> list[ConversationSummary]:
        """按最近活动返回当前登录用户的会话，用首条用户消息作标题。"""
        first_message = (
            select(Message.content)
            .where(Message.conversation_id == Conversation.id, Message.role == "user")
            .order_by(Message.id)
            .limit(1)
            .scalar_subquery()
        )
        last_message = (
            select(func.max(Message.created_at))
            .where(Message.conversation_id == Conversation.id)
            .scalar_subquery()
        )
        last_message_id = (
            select(func.max(Message.id))
            .where(Message.conversation_id == Conversation.id)
            .scalar_subquery()
        )
        statement = (
            select(Conversation.id, Conversation.created_at, first_message)
            .join(ConversationOwner, ConversationOwner.conversation_id == Conversation.id)
            .where(ConversationOwner.phone_number == phone_number)
            .order_by(func.coalesce(last_message, Conversation.created_at).desc(), last_message_id.desc(), Conversation.id.desc())
        )
        async with self._sessions() as session:
            rows = (await session.execute(statement)).all()

        conversations = []
        for conversation_id, created_at, content in rows:
            title = " ".join((content or "").split()) or "新会话"
            if len(title) > 25:
                title = f"{title[:25]}…"
            conversations.append(ConversationSummary(id=conversation_id, created_at=created_at, title=title))
        return conversations

    async def require_owner(self, conversation_id: int, phone_number: str) -> None:
        """读取或写入客服会话前校验归属。"""
        async with self._sessions() as session:
            owner = await session.get(ConversationOwner, conversation_id)
            if owner is None or owner.phone_number != phone_number:
                raise RecordNotFoundError("当前用户下找不到该会话")
