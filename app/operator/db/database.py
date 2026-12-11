
import asyncio

from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.operator.db.models import MockBase
from app.config import get_settings


settings = get_settings()


def _build_mock_engine(database: str):
    url = URL.create(
        drivername="mysql+asyncmy",
        username=settings.mysql_user,
        password=settings.mysql_password.get_secret_value(),
        host=settings.mysql_host,
        port=settings.mysql_port,
        database=database,
        query={"charset": "utf8mb4"},
    )
    return create_async_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5})


engine = _build_mock_engine(settings.mysql_database_mock)
session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)


async def initialize_mock_db() -> None:
    """创建模拟运营商数据库表。"""
    async with engine.begin() as connection:
        await connection.run_sync(MockBase.metadata.create_all)



async def main():
    try:
        await initialize_mock_db()
        print("模拟运营商数据库初始化成功")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
