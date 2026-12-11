from fastapi import APIRouter

from app.db.database import session_factory
from app.schemas.operation import OperationRead
from app.services.operations import OperationService

router = APIRouter(tags=["操作"])
service = OperationService(session_factory)


@router.get("/tickets/{ticket_id}/operations")
async def list_operations(ticket_id: int) -> list[OperationRead]:
    return await service.list_by_ticket(ticket_id)
