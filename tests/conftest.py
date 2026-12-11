import asyncio
import json
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, ConnectError, MockTransport
from sqlalchemy import MetaData, String
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.telecom import TelecomClient
from app.agent_nano.mcp import client as operator_mcp
from app.config import get_settings
from app.db.models import Base
from app.operator.db.models import MockAccount, MockBase, MockLine, MockPackage
from app.operator.services.accounts import AccountService
from app.operator.services.lines import LineService
from app.operator.services.orders import OrderService
from app.operator.services.packages import PackageService as OperatorPackageService
from app.schemas.auth import UserProfile
from app.services.confirmation_followups import ConfirmationFollowUpService
from app.services.conversations import ConversationService
from app.services.messages import MessageService
from app.services.packages import PackageService
from app.services.recharges import RechargeService
from app.services.roaming import RoamingService
from app.services.users import UserService


def pytest_addoption(parser):
    parser.addoption("--real-model", action="store_true", help="用合成数据测试当前配置的真实模型")
    parser.addoption("--benchmark", action="store_true", help="运行固定的 Agent 评测场景，需要 --real-model")


def pytest_collection_modifyitems(config, items):
    for item in items:
        if item.get_closest_marker("real_model") and not config.getoption("--real-model"):
            item.add_marker(pytest.mark.skip(reason="使用 --real-model 才调用模型 API"))
        elif item.get_closest_marker("benchmark") and not config.getoption("--benchmark"):
            item.add_marker(pytest.mark.skip(reason="使用 --benchmark 才运行固定场景评测"))


@dataclass
class BillingSystem:
    client: AsyncClient
    users: UserService
    messages: MessageService
    packages: PackageService
    recharges: RechargeService
    roaming: RoamingService
    operator_sessions: async_sessionmaker[AsyncSession]
    user: UserProfile
    password: str
    line_id: str
    old_package: str
    target_package: str


@pytest.fixture
def isolated_service_settings(monkeypatch, request):
    # 路由导入时会读取配置，测试用的账务请求只访问进程内的应用。
    monkeypatch.setenv("MYSQL_DATABASE", "unused_test_platform")
    monkeypatch.setenv("MYSQL_DATABASE_MOCK", "unused_test_operator")
    monkeypatch.setenv("TELECOM_API_BASE_URL", "http://operator.test")
    if not request.node.get_closest_marker("real_model"):
        monkeypatch.setenv("MODEL_BASE_URL", "http://model.test/v1")
        monkeypatch.setenv("MODEL_API_KEY", "isolated-test-key")
        monkeypatch.setenv("MODEL_NAME", "isolated-test-model")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest_asyncio.fixture
async def billing_system(monkeypatch, isolated_service_settings):
    from app.api import agent, auth, conversations, register as register_platform
    from app.operator.api import accounts, lines, orders, packages as operator_packages

    platform_engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    operator_engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with platform_engine.begin() as connection:
            await connection.exec_driver_sql("PRAGMA foreign_keys = ON")
            await connection.run_sync(Base.metadata.create_all)

        # SQLite 的 BINARY 同样区分幂等键的大小写。只调整测试表的定义副本。
        operator_metadata = MetaData()
        for table in MockBase.metadata.sorted_tables:
            test_table = table.to_metadata(operator_metadata)
            for column in test_table.columns:
                if isinstance(column.type, String) and column.type.collation == "utf8mb4_bin":
                    column.type = String(column.type.length, collation="BINARY")
        async with operator_engine.begin() as connection:
            await connection.exec_driver_sql("PRAGMA foreign_keys = ON")
            await connection.run_sync(operator_metadata.create_all)

        platform_sessions = async_sessionmaker(platform_engine, expire_on_commit=False)
        operator_sessions = async_sessionmaker(operator_engine, expire_on_commit=False)
        user = UserProfile(phone_number="13000000001", name="测试用户")
        line_id, old_package, target_package = "test-line", "TEST-OLD", "TEST-60"
        async with operator_sessions.begin() as session:
            session.add_all([
                MockPackage(package_id=old_package, package_detail="5 GB 流量", supported_regions=["中国"],
                            package_price=20, package_type="domestic"),
                MockPackage(package_id=target_package, package_detail="20 GB 流量，100 分钟通话，有效期30天",
                            supported_regions=["中国"], package_price=60, package_type="domestic"),
            ])
            await session.flush()
            session.add(MockAccount(phone_number=user.phone_number, line_id=line_id, customer_name=user.name,
                                    balance=30, package_id=old_package))
            await session.flush()
            session.add(MockLine(phone_number=user.phone_number, line_id=line_id, roaming_enabled=False))

        operator_app = FastAPI()
        monkeypatch.setattr(accounts, "account_service", AccountService(operator_sessions))
        monkeypatch.setattr(lines, "line_service", LineService(operator_sessions))
        monkeypatch.setattr(orders, "order_service", OrderService(operator_sessions))
        monkeypatch.setattr(operator_packages, "package_service", OperatorPackageService(operator_sessions))
        for router in (accounts.router, lines.router, orders.router, operator_packages.router):
            operator_app.include_router(router)

        def connect_to_test_operator(client):
            client._client = AsyncClient(transport=ASGITransport(app=operator_app), base_url="http://operator.test")

        monkeypatch.setattr(TelecomClient, "__init__", connect_to_test_operator)

        platform_app = FastAPI()
        users = UserService(platform_sessions)
        conversation_service = ConversationService(platform_sessions)
        message_service = MessageService(platform_sessions)
        packages = PackageService(platform_sessions)
        recharges = RechargeService(platform_sessions)
        roaming = RoamingService(platform_sessions)
        monkeypatch.setattr(auth, "users", users)
        monkeypatch.setattr(conversations, "conversations", conversation_service)
        monkeypatch.setattr(conversations, "messages", message_service)
        monkeypatch.setattr(agent, "session_factory", platform_sessions)
        monkeypatch.setattr(agent, "conversations", conversation_service)
        monkeypatch.setattr(agent, "messages", message_service)
        monkeypatch.setattr(agent, "users", users)
        monkeypatch.setattr(agent, "packages", packages)
        monkeypatch.setattr(agent, "recharges", recharges)
        monkeypatch.setattr(agent, "roaming", roaming)
        monkeypatch.setattr(agent, "follow_ups", ConfirmationFollowUpService(platform_sessions))
        register_platform(platform_app)

        password = "local-test-password"
        await users.create_user(user, password=password)
        async with AsyncClient(transport=ASGITransport(app=platform_app), base_url="http://platform.test") as client:
            login = await client.post("/auth/login", json={"phone_number": user.phone_number, "password": password})
            assert login.status_code == 200, login.text
            client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
            yield BillingSystem(
                client=client, users=users, messages=message_service, packages=packages, recharges=recharges,
                roaming=roaming, operator_sessions=operator_sessions, user=user, password=password, line_id=line_id,
                old_package=old_package, target_package=target_package,
            )
    finally:
        await platform_engine.dispose()
        await operator_engine.dispose()


@pytest_asyncio.fixture
async def conversation_id(billing_system):
    response = await billing_system.client.post("/conversations")
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
def disconnected_operator(monkeypatch):
    @contextmanager
    def disconnect():
        def unavailable(*args):
            raise ConnectError("模拟运营商断线")

        def connect(client):
            client._client = AsyncClient(base_url="http://operator.test", transport=MockTransport(unavailable))

        with monkeypatch.context() as changes:
            changes.setattr(TelecomClient, "__init__", connect)
            changes.setattr(operator_mcp, "open_operator_mcp", unavailable)
            yield

    return disconnect


@pytest_asyncio.fixture
async def operator_discovery(billing_system, monkeypatch):
    """模拟 MCP 连接，查询仍通过实际运营商路由读取测试库。"""
    loop = asyncio.get_running_loop()
    methods = {
        "get_account_by_phone_number": ("phone_number", TelecomClient.get_account_by_id),
        "list_packages": (None, TelecomClient.list_packages),
        "get_package": ("package_id", TelecomClient.get_package),
        "get_line": ("line_id", TelecomClient.get_line),
        "get_line_by_phone_number": ("phone_number", TelecomClient.get_line_by_phone_number),
        "get_operation": ("operation_id", TelecomClient.get_operation),
    }
    calls = []

    class TestOperatorMCP:
        name = "operator"

        def list_tools(self):
            return [
                {"name": name, "inputSchema": {
                    "type": "object",
                    "properties": {parameter: {"type": "string"}} if parameter else {},
                    "required": [parameter] if parameter else [],
                }}
                for name, (parameter, _) in methods.items()
            ]

        def call_tool(self, name, arguments):
            calls.append((name, arguments))
            parameter, method = methods[name]

            async def query():
                client = TelecomClient()
                try:
                    return await method(client, arguments[parameter]) if parameter else await method(client)
                finally:
                    await client.close()

            result = asyncio.run_coroutine_threadsafe(query(), loop).result(timeout=5)
            return json.dumps(result, ensure_ascii=False)

    monkeypatch.setattr(operator_mcp, "open_operator_mcp", lambda: nullcontext(TestOperatorMCP()))
    return calls


@pytest.fixture
def real_model_chat(billing_system, conversation_id, operator_discovery):
    settings = get_settings()
    if not settings.model_name or not settings.model_api_key.get_secret_value():
        pytest.fail("请配置 MODEL_NAME 和 MODEL_API_KEY 后再跑真实模型评测")
    url = f"/conversations/{conversation_id}/chat/stream"

    async def chat(question):
        response = await billing_system.client.post(url, json={"content": question})
        events = []
        for frame in response.text.strip().split("\n\n"):
            if frame.startswith("event: "):
                event, data = frame.splitlines()
                events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
        assert response.status_code == 200 and events and events[-1][0] == "result", (question, response.text)
        tools = [data.get("tool") for kind, data in events if kind == "progress" and data["kind"] == "tool_started"]
        return events[-1][1], tools

    return chat
