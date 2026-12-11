"""Service 基类。"""
from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


class BaseService:
    """所有运营商 Service 的基类。"""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def read_session(self) -> AsyncGenerator[AsyncSession, None]:
        """创建用于查询的 Session。

        退出代码块时自动关闭，不自动提交。
        """

        async with self._session_factory() as session:
            yield session

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[AsyncSession, None]:
        """创建带事务管理的 Session。

        正常结束时自动提交；
        出现异常时自动回滚；
        最后自动关闭 Session。
        """

        async with self._session_factory.begin() as session:
            yield session

