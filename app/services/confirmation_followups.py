from typing import Literal

from sqlalchemy import select

from app.db.models import Message, PackageFollowUp, PackageIntent, RechargeFollowUp, RechargeIntent
from app.schemas.message import MessageRead
from app.services.base import BaseService, RecordNotFoundError, StateConflictError


FollowUpKind = Literal["recharge", "package"]

_models = {
    "recharge": (RechargeFollowUp, RechargeIntent, RechargeIntent.id),
    "package": (PackageFollowUp, PackageIntent, PackageIntent.confirmation_id),
}


class ConfirmationFollowUpService(BaseService):
    async def get_message(self, kind: FollowUpKind, confirmation_id: str, status: str) -> MessageRead | None:
        follow_up, _, _ = _models[kind]
        statement = (
            select(Message)
            .join(follow_up, follow_up.message_id == Message.id)
            .where(follow_up.confirmation_id == confirmation_id, follow_up.status == status)
        )
        async with self._sessions() as session:
            message = await session.scalar(statement)
            return MessageRead.model_validate(message) if message is not None else None

    async def save_message(
        self, kind: FollowUpKind, conversation_id: int, phone_number: str, confirmation_id: str, status: str, answer: str,
    ) -> MessageRead:
        follow_up, intent_type, confirmation_column = _models[kind]
        async with self._sessions.begin() as session:
            # 锁住办理请求，使不同进程的重试也只写入一条跟进消息。
            intent = await session.scalar(select(intent_type).where(
                confirmation_column == confirmation_id, intent_type.conversation_id == conversation_id,
                intent_type.phone_number == phone_number,
            ).with_for_update())
            if intent is None:
                raise RecordNotFoundError("当前会话下找不到该办理请求")
            if intent.result is not None and intent.result["status"] != status:
                raise StateConflictError("办理状态已更新，请重新获取跟进回复")

            existing = await session.get(follow_up, (confirmation_id, status))
            if existing is not None:
                return MessageRead.model_validate(await session.get_one(Message, existing.message_id))
            message = Message(conversation_id=conversation_id, content=answer, role="assistant", source=f"{kind}_follow_up")
            session.add(message)
            await session.flush()
            session.add(follow_up(confirmation_id=confirmation_id, status=status, message_id=message.id))
            return MessageRead.model_validate(message)
