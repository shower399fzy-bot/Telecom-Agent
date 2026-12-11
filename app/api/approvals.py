from typing import Annotated

from fastapi import APIRouter, Header

from app.db.database import session_factory
from app.schemas.approval import ApprovalCreate, ApprovalRead, ApprovalReview
from app.services.approvals import ApprovalService

router = APIRouter(tags=["审批"])
service = ApprovalService(session_factory)


@router.post("/tickets/{ticket_id}/approvals", status_code=201)
async def request_approval(ticket_id: int, body: ApprovalCreate) -> ApprovalRead:
    return await service.request_approval(ticket_id, body)


@router.get("/tickets/{ticket_id}/approvals")
async def list_approvals(ticket_id: int) -> list[ApprovalRead]:
    return await service.list_by_ticket(ticket_id)


@router.post("/approvals/{approval_id}/review")
async def review_approval(
    approval_id: int, body: ApprovalReview,
    reviewed_by: Annotated[str, Header(alias="X-Reviewer", min_length=1, max_length=64, pattern=r"\S")],
) -> ApprovalRead:
    return await service.review(approval_id, body, reviewed_by=reviewed_by)
