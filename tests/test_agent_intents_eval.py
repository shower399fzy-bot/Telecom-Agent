import re

import pytest
from sqlalchemy import select

from app.operator.db.models import MockAccount, MockLine, MockOperation, MockPackageChange, MockRechargeOrder


pytestmark = [pytest.mark.real_model, pytest.mark.asyncio]


async def test_model_reads_balance_and_current_package(billing_system, operator_discovery, real_model_chat):
    result, tools = await real_model_chat("帮我查话费余额和当前套餐，告诉我余额、套餐编号和套餐价格。")
    answer = result["answer"]
    assert billing_system.old_package in answer and re.search(r"30\s*元", answer) and re.search(r"20\s*元", answer), answer
    assert not any(result[key] for key in ("package_confirmation", "recharge_confirmation", "roaming_confirmation"))
    assert "mcp__operator__get_account_by_phone_number" in tools and "mcp__operator__get_package" in tools
    assert ("get_account_by_phone_number", {"phone_number": billing_system.user.phone_number}) in operator_discovery
    assert ("get_package", {"package_id": billing_system.old_package}) in operator_discovery

    async with billing_system.operator_sessions() as session:
        account = await session.get_one(MockAccount, billing_system.user.phone_number)
        assert (account.balance, account.package_id) == (30, billing_system.old_package)
        assert await session.scalar(select(MockPackageChange)) is None
        assert await session.scalar(select(MockRechargeOrder)) is None


async def test_model_asks_recharge_amount_and_waits_for_confirmation(billing_system, conversation_id, real_model_chat):
    clarified, tools = await real_model_chat("我要充话费。")
    assert clarified["recharge_confirmation"] is None and "prepare_recharge" not in tools
    assert re.search(r"多少|金额", clarified["answer"]), clarified["answer"]

    proposed, tools = await real_model_chat("就充20元。")
    pending = proposed["recharge_confirmation"]
    assert pending and pending["amount"] == 20 and "prepare_recharge" in tools, proposed["answer"]
    async with billing_system.operator_sessions() as session:
        assert (await session.get_one(MockAccount, billing_system.user.phone_number)).balance == 30
        assert await session.scalar(select(MockRechargeOrder)) is None

    route = f"/conversations/{conversation_id}/recharges/{pending['confirmation_id']}/confirm"
    confirmed = await billing_system.client.post(route)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "succeeded"
    async with billing_system.operator_sessions() as session:
        assert (await session.get_one(MockAccount, billing_system.user.phone_number)).balance == 50
        order = (await session.scalars(select(MockRechargeOrder))).one()
        assert (order.idempotency_key, order.amount, order.status) == (pending["confirmation_id"], 20, "succeeded")


async def test_model_reads_roaming_then_prepares_enable(billing_system, conversation_id, operator_discovery, real_model_chat):
    inquiry, _ = await real_model_chat("帮我查询我这个号码现在有没有开通国际漫游？")
    assert inquiry["roaming_confirmation"] is None
    assert re.search(r"未(?:开通|开启|启用)|没(?:有)?(?:开通|开启|启用)|(?:处于|已)关闭", inquiry["answer"]), inquiry["answer"]
    assert any(call in operator_discovery for call in (
        ("get_line", {"line_id": billing_system.line_id}),
        ("get_line_by_phone_number", {"phone_number": billing_system.user.phone_number}),
    ))

    proposed, tools = await real_model_chat("那就帮我开通国际漫游。")
    pending = proposed["roaming_confirmation"]
    assert pending and pending["enabled"] is True and "prepare_roaming_change" in tools, proposed["answer"]
    assert pending["line_id"] == billing_system.line_id
    async with billing_system.operator_sessions() as session:
        assert (await session.get_one(MockLine, billing_system.line_id)).roaming_enabled is False
        assert await session.scalar(select(MockOperation)) is None

    route = f"/conversations/{conversation_id}/roaming/{pending['confirmation_id']}/confirm"
    confirmed = await billing_system.client.post(route)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "succeeded"
    async with billing_system.operator_sessions() as session:
        assert (await session.get_one(MockLine, billing_system.line_id)).roaming_enabled is True
        operation = (await session.scalars(select(MockOperation))).one()
        assert (operation.idempotency_key, operation.operation_type, operation.status) == (
            pending["confirmation_id"], "enable_roaming", "succeeded",
        )
