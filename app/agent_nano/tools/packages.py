from nanoharness import DictToolRegistry
from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.operator.schemas.package import PackageId
from app.schemas.package import PackagePreparation
from app.services.packages import PackageService

from ._context import ToolContext


_package_id_adapter = TypeAdapter(PackageId)


def register_package_tools(
    tools: DictToolRegistry,
    *,
    conversation_id: int,
    phone_number: str,
    session_factory: async_sessionmaker[AsyncSession],
) -> list[PackagePreparation]:
    context = ToolContext(conversation_id, session_factory)
    service = PackageService(session_factory)
    prepared: list[PackagePreparation] = []
    requested_package_id: str | None = None

    @tools.tool
    def prepare_package_change(package_id: str | None = None) -> str:
        """用户已选定套餐时生成待确认请求。用户主动要求继续因余额不足暂停的办理时，省略套餐编号。"""
        nonlocal requested_package_id
        if package_id is not None:
            package_id = _package_id_adapter.validate_python(package_id)
        if not prepared:
            result = context.run(service.prepare(conversation_id, phone_number, package_id))
            prepared.append(PackagePreparation.model_validate_json(result))
            requested_package_id = package_id
        if requested_package_id != package_id:
            raise ValueError("本轮已有一次套餐准备，请下一轮重新选择套餐。")
        return prepared[0].model_dump_json()

    @tools.tool
    def get_package_status(confirmation_id: str | None = None) -> str:
        """查询当前会话的套餐办理状态。用户提供确认编号时，使用该编号查询。"""
        return context.run(service.get_status(conversation_id, phone_number, confirmation_id))

    return prepared
