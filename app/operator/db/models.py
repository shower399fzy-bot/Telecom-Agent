
from uuid import uuid4
from datetime import datetime, timedelta, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, ForeignKeyConstraint, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


CHINA_TIMEZONE = timezone(timedelta(hours=8), name="Asia/Shanghai")


def now() -> datetime:
    return datetime.now(CHINA_TIMEZONE).replace(tzinfo=None, microsecond=0)


class MockBase(DeclarativeBase):
    pass


class MockPackage(MockBase):
    """套餐表"""
    __tablename__ = "packages"
    __table_args__ = {"mysql_engine": "InnoDB"}

    package_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    package_detail: Mapped[str] = mapped_column(Text, nullable=False)
    supported_regions: Mapped[list] = mapped_column(JSON, nullable=False)
    package_price: Mapped[int] = mapped_column(Integer, nullable=False)
    package_type: Mapped[str] = mapped_column(String(32), nullable=False)


class MockAccount(MockBase):
    """账户表"""
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("line_id", "phone_number", name="uq_account_line_phone"),
        {"mysql_engine": "InnoDB"},
    )

    phone_number: Mapped[str] = mapped_column(String(20), primary_key=True)
    line_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    customer_name: Mapped[str] = mapped_column(String(64), nullable=False)
    balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    package_id: Mapped[str | None] = mapped_column(ForeignKey("packages.package_id"), nullable=True)
    package_status: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)


class MockLine(MockBase):
    """漫游表"""
    __tablename__ = "roaming"
    __table_args__ = (
        ForeignKeyConstraint(["line_id", "phone_number"], ["accounts.line_id", "accounts.phone_number"]),
        {"mysql_engine": "InnoDB"},
    )

    line_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    phone_number: Mapped[str] = mapped_column(String(20), nullable=False)
    roaming_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MockPackageChange(MockBase):
    """保存每次套餐确认的办理结果，同一确认编号只能处理一次。"""
    __tablename__ = "package_changes"
    __table_args__ = {"mysql_engine": "InnoDB"}

    idempotency_key: Mapped[str] = mapped_column(String(100, collation="utf8mb4_bin"), primary_key=True)
    phone_number: Mapped[str] = mapped_column(ForeignKey("accounts.phone_number"), index=True)
    previous_package_id: Mapped[str | None] = mapped_column(String(32))
    package_id: Mapped[str] = mapped_column(String(32))
    amount: Mapped[int]
    balance: Mapped[int]
    status: Mapped[str] = mapped_column(String(24))
    package_status: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)


class MockRechargeOrder(MockBase):
    """充值记录表"""
    __tablename__ = "recharge_orders"
    __table_args__ = {"mysql_engine": "InnoDB"}

    recharge_id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    account_line_id: Mapped[str] = mapped_column(ForeignKey("accounts.line_id"), nullable=False, index=True)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now)
    idempotency_key: Mapped[str] = mapped_column(String(100, collation="utf8mb4_bin"), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)


class MockOperation(MockBase):
    """操作记录表"""
    __tablename__ = "operations"
    __table_args__ = {"mysql_engine": "InnoDB"}

    operation_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: uuid4().hex)
    line_id: Mapped[str] = mapped_column(ForeignKey("roaming.line_id"), nullable=False)
    operation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now)
    idempotency_key: Mapped[str] = mapped_column(String(100, collation="utf8mb4_bin"), nullable=False, unique=True)
