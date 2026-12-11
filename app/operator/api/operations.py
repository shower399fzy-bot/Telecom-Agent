
"""操作记录 API。"""

from fastapi import APIRouter, HTTPException, Query

from app.operator.db.database import session_factory
from app.operator.schemas.common import ErrorResponse
from app.operator.schemas.operation import OperationRead
from app.operator.services.errors import OperationNotFoundError
from app.operator.services.operations import OperationService


router = APIRouter(tags=["操作记录"])
operation_service = OperationService(session_factory)


@router.get("/operations/{operation_id}", response_model=OperationRead, responses={404: {"model": ErrorResponse}})
async def get_operation(operation_id: str):
    """通过操作 ID 查询操作记录"""
    try:
        return await operation_service.get_operation(operation_id)
    except OperationNotFoundError as error:
        raise HTTPException(status_code=404, detail="操作记录不存在") from error


@router.get("/operation-lookup", response_model=OperationRead, responses={404: {"model": ErrorResponse}})
async def get_operation_by_key(idempotency_key: str = Query(min_length=1, max_length=100)):
    """通过幂等键查询操作记录"""
    try:
        return await operation_service.get_operation_by_key(idempotency_key)
    except OperationNotFoundError as error:
        raise HTTPException(status_code=404, detail="该幂等键没有对应的操作记录") from error
