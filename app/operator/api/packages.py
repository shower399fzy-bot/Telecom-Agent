from fastapi import APIRouter, HTTPException, Path

from app.operator.db.database import session_factory
from app.operator.schemas.common import ErrorResponse
from app.operator.schemas.package import PackageChangeRead, PackageChangeRequest, PackageRead
from app.operator.services.errors import AccountNotFoundError, PackageChangeConflictError, PackageNotFoundError
from app.operator.services.packages import PackageService


router = APIRouter(tags=["套餐"])
package_service = PackageService(session_factory)


@router.get("/packages", response_model=list[PackageRead])
async def list_packages():
    """列出运营商当前提供的所有套餐，包含编号、说明、价格、类型和适用地区。"""
    return await package_service.list_packages()


@router.get("/packages/{package_id}", response_model=PackageRead, responses={404: {"model": ErrorResponse}})
async def get_package(package_id: str):
    """按套餐编号查询套餐详情、价格、类型和适用地区。"""
    try:
        return await package_service.get_package(package_id)
    except PackageNotFoundError as error:
        raise HTTPException(status_code=404, detail="套餐不存在") from error


@router.post("/accounts/{phone_number}/package", response_model=PackageChangeRead)
async def change_package(phone_number: str, body: PackageChangeRequest):
    """扣除已确认的套餐费用并绑定新套餐。"""
    try:
        return await package_service.change_package(phone_number, body)
    except AccountNotFoundError as error:
        raise HTTPException(status_code=404, detail="账户不存在") from error
    except PackageNotFoundError as error:
        raise HTTPException(status_code=404, detail="套餐不存在") from error
    except PackageChangeConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/package-changes/{idempotency_key}", response_model=PackageChangeRead)
async def get_package_change(idempotency_key: str = Path(min_length=1, max_length=100)):
    """按确认编号核对运营商套餐办理结果。"""
    result = await package_service.get_change(idempotency_key)
    if result is None:
        raise HTTPException(status_code=404, detail="套餐办理记录不存在")
    return result
