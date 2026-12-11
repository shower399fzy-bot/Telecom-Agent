import json

import pytest
from httpx import ReadTimeout
from nanoharness import LLMResponse, ToolCall
from sqlalchemy import select

from app.adapters.telecom import TelecomClient
from app.agent_nano import engine as agent_engine
from app.operator.db.models import MockAccount, MockLine, MockOperation, MockRechargeOrder
from app.schemas.auth import UserProfile


pytestmark = pytest.mark.asyncio


async def test_login_and_conversation_ownership(billing_system, conversation_id):
    client = billing_system.client
    user = billing_system.user
    me = await client.get("/auth/me")
    assert me.status_code == 200
    assert me.json() == user.model_dump()
    assert (await client.get("/auth/me", headers={"Authorization": ""})).status_code == 401
    assert (await client.get("/auth/me", headers={"Authorization": "Bearer invalid-test-token"})).status_code == 401
    wrong_password = await client.post("/auth/login", json={"phone_number": user.phone_number, "password": "wrong"})
    assert wrong_password.status_code == 401

    other_user = UserProfile(phone_number="13000000002", name="另一位测试用户")
    await billing_system.users.create_user(other_user, password=billing_system.password)
    login = await client.post("/auth/login", json={"phone_number": other_user.phone_number, "password": billing_system.password})
    assert login.status_code == 200
    other_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    listed = await client.get("/conversations", headers=other_headers)
    assert listed.status_code == 200 and listed.json() == []
    assert conversation_id in {item["id"] for item in (await client.get("/conversations")).json()}
    assert (await client.get(f"/conversations/{conversation_id}/messages", headers=other_headers)).status_code == 404

    recharge = await billing_system.recharges.prepare(conversation_id, user.phone_number, amount=20)
    denied = await client.post(f"/conversations/{conversation_id}/recharges/{recharge.confirmation_id}/confirm",
                               headers=other_headers)
    assert denied.status_code == 404
    async with billing_system.operator_sessions() as session:
        assert (await session.get_one(MockAccount, user.phone_number)).balance == 30
        assert await session.scalar(select(MockRechargeOrder)) is None


async def test_balance_query_stream_and_first_line_resolution(billing_system, conversation_id, operator_discovery, monkeypatch):
    user = billing_system.user
    tool_name = "mcp__operator__get_account_by_phone_number"

    class BalanceModel:
        def __init__(self, **options):
            pass

        def chat(self, messages, tools=None):
            names = {tool["function"]["name"] for tool in tools or []}
            assert tool_name in names and "mcp__operator__get_operation" not in names
            if messages[-1]["role"] == "tool":
                balance = json.loads(messages[-1]["content"])["balance"]
                return LLMResponse(content=f"当前话费余额是 {balance} 元。")
            profile = next(message["content"] for message in messages if user.phone_number in message["content"])
            assert billing_system.line_id in profile
            return LLMResponse(content="", tool_calls=[ToolCall(name=tool_name, arguments={"phone_number": user.phone_number})])

    monkeypatch.setattr(agent_engine, "OpenAIChatProvider", BalanceModel)

    client = billing_system.client
    assert (await client.get("/auth/me")).json()["line_id"] is None
    question = "我的话费余额还有多少？"
    response = await client.post(f"/conversations/{conversation_id}/chat/stream", json={"content": question})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = []
    for frame in response.text.strip().split("\n\n"):
        event, data = frame.splitlines()
        events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    assert [event for event, _ in events] == ["progress", "progress", "progress", "progress", "result"]
    assert [(data["kind"], data.get("tool")) for _, data in events[:-1]] == [
        ("model", None), ("tool_started", tool_name), ("tool_completed", tool_name), ("model", None),
    ]
    assert all(set(data) <= {"kind", "tool", "sequence"} for _, data in events[:-1])
    answer = events[-1][1]["answer"]
    assert answer == "当前话费余额是 30 元。"
    assert operator_discovery == [("get_account_by_phone_number", {"phone_number": user.phone_number})]
    assert (await client.get("/auth/me")).json()["line_id"] == billing_system.line_id
    history = await client.get(f"/conversations/{conversation_id}/messages")
    assert [(message["role"], message["content"]) for message in history.json()] == [("user", question), ("assistant", answer)]
    async with billing_system.operator_sessions() as session:
        account = await session.get_one(MockAccount, user.phone_number)
        assert (account.balance, account.package_id) == (30, billing_system.old_package)


async def test_recharge_recovers_a_lost_operator_response_and_saves_one_follow_up(billing_system, conversation_id, monkeypatch):
    client = billing_system.client
    phone_number = billing_system.user.phone_number
    amount = 20
    confirmation = await billing_system.recharges.prepare(conversation_id, phone_number, amount)
    url = f"/conversations/{conversation_id}/recharges/{confirmation.confirmation_id}"
    assert (await billing_system.recharges.get_status(conversation_id, phone_number, confirmation.confirmation_id)).status == "awaiting_confirmation"
    assert (await client.post(f"{url}/follow-up")).status_code == 409
    async with billing_system.operator_sessions() as session:
        assert (await session.get_one(MockAccount, phone_number)).balance == 30
        assert await session.scalar(select(MockRechargeOrder)) is None

    submit = TelecomClient.create_recharge_order
    submissions = []

    async def lose_response(operator_client, account_id, amount, idempotency_key):
        await submit(operator_client, account_id, amount, idempotency_key)
        submissions.append(idempotency_key)
        raise ReadTimeout("模拟运营商提交成功后响应丢失")

    monkeypatch.setattr(TelecomClient, "create_recharge_order", lose_response)
    paid = await client.post(f"{url}/confirm")
    assert paid.status_code == 200, paid.text
    assert (paid.json()["status"], paid.json()["amount"]) == ("succeeded", amount)
    assert (await client.post(f"{url}/confirm")).json() == paid.json()
    assert submissions == [confirmation.confirmation_id]

    generated = []

    class FollowUpModel:
        def __init__(self, **options):
            pass

        def chat(self, messages, tools=None):
            assert not tools
            prompt = messages[0]["content"]
            assert '"status": "succeeded"' in prompt and f'"amount": {amount}' in prompt
            generated.append(prompt)
            return LLMResponse(content=f"充值 {amount} 元成功。")

    monkeypatch.setattr(agent_engine, "OpenAIChatProvider", FollowUpModel)
    follow_up = await client.post(f"{url}/follow-up")
    assert follow_up.status_code == 200, follow_up.text
    assert follow_up.json()["result"] == paid.json()
    assert (await client.post(f"{url}/follow-up")).json() == follow_up.json()
    assert len(generated) == 1
    history = await client.get(f"/conversations/{conversation_id}/messages")
    assert [message["id"] for message in history.json()] == [follow_up.json()["message"]["id"]]

    async with billing_system.operator_sessions() as session:
        assert (await session.get_one(MockAccount, phone_number)).balance == 50
        orders = (await session.scalars(select(MockRechargeOrder))).all()
        assert [(order.recharge_id, order.amount, order.status) for order in orders] == [
            (paid.json()["recharge_id"], amount, "succeeded"),
        ]


async def test_roaming_enable_and_disable_require_confirmation(billing_system, conversation_id):
    phone_number = billing_system.user.phone_number
    line_id = billing_system.line_id
    roaming = billing_system.roaming
    assert (await roaming.prepare(conversation_id, phone_number, enabled=False)).confirmation is None
    confirmed = {}

    for enabled, operation_type in [(True, "enable_roaming"), (False, "disable_roaming")]:
        pending = (await roaming.prepare(conversation_id, phone_number, enabled)).confirmation
        assert pending is not None and pending.line_id == line_id
        status = await roaming.get_status(conversation_id, phone_number, pending.confirmation_id)
        assert status.status == "awaiting_confirmation"
        async with billing_system.operator_sessions() as session:
            assert (await session.get_one(MockLine, line_id)).roaming_enabled is (not enabled)

        url = f"/conversations/{conversation_id}/roaming/{pending.confirmation_id}/confirm"
        response = await billing_system.client.post(url)
        assert response.status_code == 200, response.text
        result = response.json()
        assert (result["status"], result["enabled"]) == ("succeeded", enabled)
        assert (await billing_system.client.post(url)).json() == result
        confirmed[pending.confirmation_id] = (result["operation_id"], operation_type, "succeeded")
        async with billing_system.operator_sessions() as session:
            assert (await session.get_one(MockLine, line_id)).roaming_enabled is enabled

    async with billing_system.operator_sessions() as session:
        operations = (await session.scalars(select(MockOperation))).all()
        assert {row.idempotency_key: (row.operation_id, row.operation_type, row.status) for row in operations} == confirmed
