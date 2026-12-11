
"""充值记录 API。"""

from fastapi import APIRouter, HTTPException, Query

from app.operator.db.database import session_factory
from app.operator.schemas.common import ErrorResponse
from app.operator.schemas.order import OrderRead
from app.operator.services.errors import AccountNotFoundError, OrderNotFoundError
from app.operator.services.orders import OrderService


router = APIRouter(tags=["充值订单"])
order_service = OrderService(session_factory)


@router.get("/order-lookup", response_model=OrderRead, responses={404: {"model": ErrorResponse}})
async def get_order_by_key(idempotency_key: str = Query(min_length=1, max_length=100)):
    """通过幂等键查询充值记录"""
    try:
        return await order_service.get_order_by_key(idempotency_key)
    except OrderNotFoundError as error:
        raise HTTPException(status_code=404, detail="该幂等键没有对应的充值记录") from error


@router.get("/orders/{recharge_id}", response_model=OrderRead, responses={404: {"model": ErrorResponse}})
async def get_order_by_id(recharge_id: str):
    """通过充值 ID 查询充值记录"""
    try:
        return await order_service.get_order_by_id(recharge_id)
    except OrderNotFoundError as error:
        raise HTTPException(status_code=404, detail="充值记录不存在") from error


@router.get("/accounts/{phone_number}/orders", response_model=list[OrderRead], responses={404: {"model": ErrorResponse}})
async def list_orders_by_phone_number(phone_number: str):
    """通过手机号查询账户的全部充值记录"""
    try:
        return await order_service.list_orders_by_phone_number(phone_number)
    except AccountNotFoundError as error:
        raise HTTPException(status_code=404, detail="账户不存在") from error
