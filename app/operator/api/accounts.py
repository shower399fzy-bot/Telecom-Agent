
"""账户 API。"""

from fastapi import APIRouter, HTTPException

from app.operator.db.database import session_factory
from app.operator.schemas.account import AccountRead
from app.operator.schemas.order import OrderRead, RechargeRequest
from app.operator.schemas.common import ErrorResponse
from app.operator.services.accounts import AccountService
from app.operator.services.errors import AccountNotFoundError, IdempotencyConflictError


router = APIRouter(tags=["账户"])
account_service = AccountService(session_factory)


@router.get("/lines/{line_id}/account", response_model=AccountRead, responses={404: {"model": ErrorResponse}})
async def get_account_by_lineid(line_id: str):
    """通过线路 ID 查询账户"""
    try:
        return await account_service.get_account_by_lineid(line_id)
    except AccountNotFoundError as error:
        raise HTTPException(status_code=404, detail="账户不存在") from error


@router.get("/accounts/{phone_number}", response_model=AccountRead, responses={404: {"model": ErrorResponse}})
async def get_account_by_phone_number(phone_number: str):
    """通过手机号查询账户"""
    try:
        return await account_service.get_account_by_phone_number(phone_number)
    except AccountNotFoundError as error:
        raise HTTPException(status_code=404, detail="账户不存在") from error


@router.post("/accounts/{phone_number}/orders", response_model=OrderRead, responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}})
async def create_recharge_order(phone_number: str, body: RechargeRequest):
    """通过手机号充值，支持幂等请求"""
    try:
        return await account_service.recharge(phone_number, body.amount, body.idempotency_key)
    except AccountNotFoundError as error:
        raise HTTPException(status_code=404, detail="账户不存在") from error
    except IdempotencyConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
