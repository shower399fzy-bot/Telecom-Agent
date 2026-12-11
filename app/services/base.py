from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


class RecordNotFoundError(LookupError):
    pass


class StateConflictError(ValueError):
    pass


class BaseService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]):
        """保存异步会话工厂，供业务方法按需创建会话。"""
        self._sessions = session_factory
