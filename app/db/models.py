"""排障平台的数据模型。补充主键后再启用各表的 ORM 映射。"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> datetime:
    return datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None, microsecond=0)


class Base(DeclarativeBase):
    pass


class User(Base):
    """客服平台用户，线路可在首次查询后补齐。"""
    __tablename__ = "users"

    phone_number: Mapped[str] = mapped_column(String(20), primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(128))
    name: Mapped[str] = mapped_column(String(64))
    line_id: Mapped[str | None] = mapped_column(String(64))


class LoginSession(Base):
    """存储令牌摘要和 UTC 到期时间，令牌原文仅在登录时返回。"""
    __tablename__ = "login_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    phone_number: Mapped[str] = mapped_column(ForeignKey("users.phone_number"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Conversation(Base):
    """一次客户会话，可在建单前保存消息。"""
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ConversationOwner(Base):
    """关联登录用户与客服会话。"""
    __tablename__ = "conversation_owners"

    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), primary_key=True)
    phone_number: Mapped[str] = mapped_column(ForeignKey("users.phone_number"), index=True)


class RechargeIntent(Base):
    """充值待确认记录。编号同时作为运营商幂等键。"""
    __tablename__ = "recharge_intents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    phone_number: Mapped[str] = mapped_column(ForeignKey("users.phone_number"))
    amount: Mapped[int]
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    result: Mapped[dict | None] = mapped_column(JSON)


class RoamingIntent(Base):
    """待确认的漫游变更，确认编号同时作为运营商幂等键。"""
    __tablename__ = "roaming_intents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    phone_number: Mapped[str] = mapped_column(ForeignKey("users.phone_number"))
    line_id: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool]
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    result: Mapped[dict | None] = mapped_column(JSON)


class PackageIntent(Base):
    """本会话的套餐确认请求及办理结果。"""
    __tablename__ = "package_intents"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    confirmation_id: Mapped[str] = mapped_column(String(32), unique=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    phone_number: Mapped[str] = mapped_column(ForeignKey("users.phone_number"))
    previous_package_id: Mapped[str | None] = mapped_column(String(32))
    package_id: Mapped[str] = mapped_column(String(32))
    amount: Mapped[int]
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    result: Mapped[dict | None] = mapped_column(JSON)


class Ticket(Base):
    """工单表:id,保障标题,保障线路,工单状态,创建事件"""
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200))
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    line_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="diagnosing")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Message(Base):
    """消息表:id,工单id,模型消息角色,业务来源,消息内容"""
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), index=True)
    role: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(32))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class RechargeFollowUp(Base):
    """同一充值确认编号的每种结果状态只关联一条跟进消息。"""
    __tablename__ = "recharge_followups"

    confirmation_id: Mapped[str] = mapped_column(ForeignKey("recharge_intents.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"), unique=True)


class PackageFollowUp(Base):
    """同一套餐确认编号的每种办理结果只关联一条跟进消息。"""
    __tablename__ = "package_followups"

    confirmation_id: Mapped[str] = mapped_column(ForeignKey("package_intents.confirmation_id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(24), primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"), unique=True)


class Evidence(Base):
    """证据表:id,工单id,证据来源,证据类型,查询结果"""
    __tablename__ = "evidence"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    source: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(64))
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

class Approval(Base):
    """审批表:id,工单id,证据id,行为,参数,状态"""
    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id"))
    action: Mapped[str] = mapped_column(String(64))
    parameters: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), default="pending")
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True) #审批人员标识
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True) #审批时间
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True) #审批或拒绝说明
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

class Operation(Base):
    """操作表"""
    __tablename__ = "operations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    approval_id: Mapped[int] = mapped_column(
        ForeignKey("approvals.id"), unique=True
    )
    #操作动作和参数
    action: Mapped[str] = mapped_column(String(64))
    parameters: Mapped[dict] = mapped_column(JSON)
    #同一次操作重试时使用同一个键，让外部接口识别重复请求
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True)
    #运营商接口返回的操作 ID，供后续查询执行结果
    external_operation_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )

    status: Mapped[str] = mapped_column(String(32), default="pending")
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now, onupdate=now
    )
