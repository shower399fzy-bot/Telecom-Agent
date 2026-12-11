"""排障平台的异步 MySQL 连接。"""

from sqlalchemy import URL
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from app.db.models import Base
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

engine = _build_mock_engine(settings.mysql_database)
session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)


async def initialize_mock_db() -> None:
    """创建表并写入初始线路数据。"""

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)