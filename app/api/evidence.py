from fastapi import APIRouter

from app.db.database import session_factory
from app.schemas.evidence import EvidenceCreate, EvidenceRead
from app.services.evidence import EvidenceService

router = APIRouter(tags=["证据"])
service = EvidenceService(session_factory)


@router.post("/tickets/{ticket_id}/evidence", status_code=201)
async def add_evidence(ticket_id: int, body: EvidenceCreate) -> EvidenceRead:
    return await service.add_evidence(ticket_id, body)


@router.get("/tickets/{ticket_id}/evidence")
async def list_evidence(ticket_id: int) -> list[EvidenceRead]:
    return await service.list_by_ticket(ticket_id)
