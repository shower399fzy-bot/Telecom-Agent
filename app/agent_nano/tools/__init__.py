from nanoharness import DictToolRegistry
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.schemas.recharge import RechargeConfirmation

from ._context import ToolContext
from .recharge import register_recharge_tools


def register_platform_tools(
    tools: DictToolRegistry,
    *,
    conversation_id: int,
    session_factory: async_sessionmaker[AsyncSession],
    phone_number: str | None = None,
) -> list[RechargeConfirmation]:
    """在后端事件循环中为当前会话注册工具，通过 arun 或 astream 运行 Agent。"""
    context = ToolContext(conversation_id, session_factory)
    return register_recharge_tools(tools, context, phone_number) if phone_number is not None else []
