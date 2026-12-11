import asyncio
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.adapters.telecom import TelecomClient
from app.db.models import LoginSession, User
from app.operator.schemas.line import LineRead
from app.schemas.auth import LoginResponse, UserProfile

from .base import BaseService, RecordNotFoundError, StateConflictError


_PASSWORD_ROUNDS = 600_000
_SESSION_DURATION = timedelta(hours=8)
# 未知账号也执行一次密码校验，避免从响应时间轻易推测账号是否存在。
_DUMMY_PASSWORD_HASH = f"{_PASSWORD_ROUNDS}${'00' * 16}${'00' * 32}"


def _password_hash(password: str, salt: bytes, rounds: int = _PASSWORD_ROUNDS) -> str:
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds)
    return f"{rounds}${salt.hex()}${digest.hex()}"


def _password_matches(password: str, stored: str) -> bool:
    rounds, salt, _ = stored.split("$")
    return hmac.compare_digest(_password_hash(password, bytes.fromhex(salt), int(rounds)), stored)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class UserService(BaseService):
    async def create_user(self, profile: UserProfile, *, password: str = "111111") -> UserProfile:
        """由本地管理命令开户；默认密码单独加盐后入库。"""
        password_hash = await asyncio.to_thread(_password_hash, password, secrets.token_bytes(16))
        try:
            async with self._sessions.begin() as session:
                session.add(User(**profile.model_dump(), password_hash=password_hash))
        except IntegrityError as error:
            raise StateConflictError("该手机号已注册") from error
        return profile

    async def login(self, phone_number: str, password: str) -> LoginResponse | None:
        async with self._sessions() as session:
            user = await session.get(User, phone_number)
            password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
            profile = UserProfile.model_validate(user) if user is not None else None

        valid = await asyncio.to_thread(_password_matches, password, password_hash)
        if not valid or profile is None:
            return None

        token = secrets.token_urlsafe(32)
        async with self._sessions.begin() as session:
            session.add(LoginSession(
                token_hash=hashlib.sha256(token.encode()).hexdigest(),
                phone_number=phone_number,
                expires_at=_utc_now() + _SESSION_DURATION,
            ))
        return LoginResponse(access_token=token, expires_in=int(_SESSION_DURATION.total_seconds()), user=profile)

    async def get_logged_in_user(self, token: str) -> UserProfile | None:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        async with self._sessions() as session:
            user = await session.scalar(
                select(User).join(LoginSession).where(
                    LoginSession.token_hash == token_hash, LoginSession.expires_at > _utc_now()
                )
            )
            return UserProfile.model_validate(user) if user is not None else None

    async def resolve_line(self, profile: UserProfile) -> UserProfile:
        if profile.line_id is not None:
            return profile

        client = TelecomClient()
        try:
            line = LineRead.model_validate(await client.get_line_by_phone_number(profile.phone_number))
        except (httpx.HTTPError, ValueError):
            # 运营商暂时查不到时，保留手机号，让 Agent 继续处理当前问题。
            return profile
        finally:
            await client.close()

        if line.phone_number != profile.phone_number or not 1 <= len(line.line_id) <= 64:
            return profile

        async with self._sessions.begin() as session:
            user = await session.get(User, profile.phone_number, with_for_update=True)
            if user is None:
                raise RecordNotFoundError("用户不存在")
            # 并发查询时保留已经写入的线路绑定。
            if user.line_id is None:
                user.line_id = line.line_id
            return UserProfile.model_validate(user)
