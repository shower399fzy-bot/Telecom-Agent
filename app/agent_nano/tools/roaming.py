from nanoharness import DictToolRegistry
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.schemas.roaming import RoamingPreparation
from app.services.roaming import RoamingService

from ._context import ToolContext


def register_roaming_tool(
    tools: DictToolRegistry,
    *,
    conversation_id: int,
    phone_number: str,
    session_factory: async_sessionmaker[AsyncSession],
) -> list[RoamingPreparation]:
    context = ToolContext(conversation_id, session_factory)
    service = RoamingService(session_factory)
    prepared: list[RoamingPreparation] = []
    requested_state: bool | None = None

    @tools.tool
    def prepare_roaming_change(enabled: bool) -> str:
        """核实登录用户的线路和漫游状态。true 表示开通，false 表示关闭，需要变更时生成待确认请求。"""
        nonlocal requested_state
        if not isinstance(enabled, bool):
            raise ValueError("请用 true 开通漫游，或用 false 关闭漫游。")
        if not prepared:
            result = context.run(service.prepare(conversation_id, phone_number, enabled))
            prepared.append(RoamingPreparation.model_validate_json(result))
            requested_state = enabled
        if requested_state != enabled:
            raise ValueError("本轮已有一次漫游请求，请下一轮重新核对变更方向。")
        return prepared[0].model_dump_json()

    @tools.tool
    def get_roaming_status(confirmation_id: str | None = None) -> str:
        """查询本会话的漫游办理结果。用户提供确认编号时用该编号查询。"""
        return context.run(service.get_status(conversation_id, phone_number, confirmation_id))

    return prepared
