from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.db.database import session_factory
from app.schemas.auth import LoginRequest, LoginResponse, UserProfile
from app.services.users import UserService


router = APIRouter(prefix="/auth", tags=["用户登录"])
users = UserService(session_factory)
bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UserProfile:
    """从服务端登录会话读取用户资料，供会话接口和 Agent 复用。"""
    user = await users.get_logged_in_user(credentials.credentials) if credentials else None
    if user is None:
        raise _unauthorized("请登录后再试")
    return user


CurrentUser = Annotated[UserProfile, Depends(get_current_user)]


@router.post("/login")
async def login(body: LoginRequest) -> LoginResponse:
    result = await users.login(body.phone_number, body.password.get_secret_value())
    if result is None:
        raise _unauthorized("手机号或密码错误")
    return result


@router.get("/me")
async def get_profile(user: CurrentUser) -> UserProfile:
    return user
