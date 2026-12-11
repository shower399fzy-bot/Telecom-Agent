import asyncio
from collections.abc import Coroutine
from typing import Any

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

class ToolContext:
    def __init__(self, conversation_id: int, sessions: async_sessionmaker[AsyncSession]):
        self.conversation_id = conversation_id
        self.sessions = sessions
        self._loop = asyncio.get_running_loop()

    def run(self, operation: Coroutine[Any, Any, BaseModel]) -> str:
        """从 NanoHarness 工作线程把数据库操作提交回后端事件循环。"""
        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            running_loop = None
        if running_loop is self._loop or not self._loop.is_running():
            operation.close()
            raise RuntimeError("请在后端事件循环中通过 arun() 或 astream() 执行 Agent")

        result = asyncio.run_coroutine_threadsafe(operation, self._loop).result()
        return result.model_dump_json()
