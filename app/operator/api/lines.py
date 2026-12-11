
"""线路漫游 API。"""

from fastapi import APIRouter, HTTPException

from app.operator.db.database import session_factory
from app.operator.schemas.common import ErrorResponse
from app.operator.schemas.line import LineRead
from app.operator.schemas.operation import RoamingRequest, OperationRead
from app.operator.services.errors import LineNotFoundError, IdempotencyConflictError
from app.operator.services.lines import LineService


router = APIRouter(prefix="/lines", tags=["线路"])
line_service = LineService(session_factory)


@router.get("/{line_id}", response_model=LineRead, responses={404: {"model": ErrorResponse}})
async def get_line(line_id: str):
    """通过线路 ID 查询漫游状态"""
    try:
        return await line_service.get_line(line_id)
    except LineNotFoundError as error:
        raise HTTPException(status_code=404, detail="线路不存在") from error


@router.get("/phone/{phone_number}", response_model=LineRead, responses={404: {"model": ErrorResponse}})
async def get_line_by_phone_number(phone_number: str):
    """通过手机号查询漫游状态"""
    try:
        return await line_service.get_line_by_phone_number(phone_number)
    except LineNotFoundError as error:
        raise HTTPException(status_code=404, detail="线路不存在") from error


@router.post("/{line_id}/roaming/enable", response_model=OperationRead, responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}})
async def enable_roaming(line_id: str, body: RoamingRequest):
    """开通国际漫游"""
    try:
        return await line_service.enable_roaming(line_id, body.idempotency_key)
    except LineNotFoundError as error:
        raise HTTPException(status_code=404, detail="线路不存在") from error
    except IdempotencyConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/{line_id}/roaming/disable", response_model=OperationRead, responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}})
async def disable_roaming(line_id: str, body: RoamingRequest):
    """关闭国际漫游"""
    try:
        return await line_service.disable_roaming(line_id, body.idempotency_key)
    except LineNotFoundError as error:
        raise HTTPException(status_code=404, detail="线路不存在") from error
    except IdempotencyConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
