from fastapi import APIRouter

from app.api.auth import CurrentUser
from app.db.database import session_factory
from app.schemas.conversation import ConversationRead, ConversationSummary
from app.schemas.message import MessageCreate, MessageRead
from app.services.conversations import ConversationService
from app.services.messages import MessageService

router = APIRouter(prefix="/conversations", tags=["会话"])
conversations = ConversationService(session_factory)
messages = MessageService(session_factory)


@router.post("", status_code=201)
async def create_conversation(user: CurrentUser) -> ConversationRead:
    return await conversations.create_conversation(phone_number=user.phone_number)


@router.get("")
async def list_conversations(user: CurrentUser) -> list[ConversationSummary]:
    """获取当前登录用户的会话列表。"""
    return await conversations.list_conversations(user.phone_number)


@router.post("/{conversation_id}/messages", status_code=201)
async def add_message(conversation_id: int, body: MessageCreate, user: CurrentUser) -> MessageRead:
    await conversations.require_owner(conversation_id, user.phone_number)
    return await messages.add_to_conversation(conversation_id, body)


@router.get("/{conversation_id}/messages")
async def list_messages(conversation_id: int, user: CurrentUser) -> list[MessageRead]:
    await conversations.require_owner(conversation_id, user.phone_number)
    return await messages.list_by_conversation(conversation_id)
