from fastapi import APIRouter

from app.db.database import session_factory
from app.schemas.message import MessageCreate, MessageRead
from app.services.messages import MessageService

router = APIRouter(tags=["消息"])
service = MessageService(session_factory)


@router.post("/tickets/{ticket_id}/messages", status_code=201)
async def add_message(ticket_id: int, body: MessageCreate) -> MessageRead:
    return await service.add_message(ticket_id, body)


@router.get("/tickets/{ticket_id}/messages")
async def list_messages(ticket_id: int) -> list[MessageRead]:
    return await service.list_by_ticket(ticket_id)
