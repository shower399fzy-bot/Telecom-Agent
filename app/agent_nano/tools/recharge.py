from nanoharness import DictToolRegistry

from app.schemas.recharge import RechargeConfirmation
from app.services.recharges import RechargeService

from ._context import ToolContext


def register_recharge_tools(
    tools: DictToolRegistry, context: ToolContext, phone_number: str
) -> list[RechargeConfirmation]:
    service = RechargeService(context.sessions)
    prepared: list[RechargeConfirmation] = []

    @tools.tool
    def prepare_recharge(amount: int) -> str:
        """为当前登录手机号生成待确认充值。金额是整数元，调用后等待用户确认。"""
        if not prepared:
            result = context.run(service.prepare(context.conversation_id, phone_number, amount))
            prepared.append(RechargeConfirmation.model_validate_json(result))
        if prepared[0].amount != amount:
            raise ValueError("本轮已有一笔待确认充值，请下一轮重新核对金额。")
        return prepared[0].model_dump_json()

    @tools.tool
    def get_recharge_status(confirmation_id: str | None = None) -> str:
        """查询当前会话的充值状态。用户提供确认编号时传入该编号，否则尝试定位这一笔。"""
        return context.run(service.get_status(context.conversation_id, phone_number, confirmation_id))

    return prepared
