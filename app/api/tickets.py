from fastapi import APIRouter

from app.db.database import session_factory
from app.schemas.ticket import TicketCreate, TicketRead, TicketStatusUpdate
from app.services.tickets import TicketService

router = APIRouter(tags=["工单"])
service = TicketService(session_factory)


@router.post("/tickets", status_code=201)
async def create_ticket(body: TicketCreate) -> TicketRead:
    return await service.create_ticket(body)


@router.get("/tickets/{ticket_id}")
async def get_ticket(ticket_id: int) -> TicketRead:
    return await service.get_ticket(ticket_id)


@router.patch("/tickets/{ticket_id}/status")
async def update_ticket_status(ticket_id: int, body: TicketStatusUpdate) -> TicketRead:
    return await service.update_status(ticket_id, body.status)
