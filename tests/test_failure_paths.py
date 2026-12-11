import re

import pytest
from sqlalchemy import select

from app.operator.db.models import MockAccount, MockPackage, MockPackageChange, MockRechargeOrder


pytestmark = pytest.mark.asyncio


async def test_recharge_recovers_with_same_confirmation_after_operator_outage(billing_system, conversation_id, disconnected_operator):
    client = billing_system.client
    phone = billing_system.user.phone_number
    pending = await billing_system.recharges.prepare(conversation_id, phone, amount=20)
    url = f"/conversations/{conversation_id}/recharges/{pending.confirmation_id}/confirm"

    with disconnected_operator():
        unavailable = await client.post(url)
        assert unavailable.status_code == 200, unavailable.text
        assert unavailable.json()["status"] == "unknown"
        assert (await client.post(url)).json() == unavailable.json()
        status = await billing_system.recharges.get_status(conversation_id, phone, pending.confirmation_id)
        assert status.status == "unknown"

    async with billing_system.operator_sessions() as session:
        assert (await session.get_one(MockAccount, phone)).balance == 30
        assert await session.scalar(select(MockRechargeOrder)) is None

    recovered = await client.post(url)
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["status"] == "succeeded"
    assert (await client.post(url)).json() == recovered.json()
    async with billing_system.operator_sessions() as session:
        assert (await session.get_one(MockAccount, phone)).balance == 50
        order = (await session.scalars(select(MockRechargeOrder))).one()
        assert (order.idempotency_key, order.amount, order.status) == (pending.confirmation_id, 20, "succeeded")


async def test_package_price_change_requires_a_new_confirmation(billing_system, conversation_id):
    client = billing_system.client
    phone = billing_system.user.phone_number
    target_package = billing_system.target_package
    sessions = billing_system.operator_sessions
    async with sessions.begin() as session:
        account = await session.get_one(MockAccount, phone)
        account.balance = 100

    old = (await billing_system.packages.prepare(conversation_id, phone, target_package)).confirmation
    assert old and old.amount == 60
    async with sessions.begin() as session:
        package = await session.get_one(MockPackage, target_package)
        package.package_price = 65

    old_url = f"/conversations/{conversation_id}/packages/{old.confirmation_id}/confirm"
    rejected = await client.post(old_url)
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "failed"
    async with sessions() as session:
        account = await session.get_one(MockAccount, phone)
        assert (account.balance, account.package_id) == (100, billing_system.old_package)
        assert await session.scalar(select(MockPackageChange)) is None

    new = (await billing_system.packages.prepare(conversation_id, phone, target_package)).confirmation
    assert new and new.amount == 65 and new.confirmation_id != old.confirmation_id
    accepted = await client.post(f"/conversations/{conversation_id}/packages/{new.confirmation_id}/confirm")
    assert accepted.status_code == 200, accepted.text
    assert (accepted.json()["status"], accepted.json()["balance"]) == ("succeeded", 35)
    assert (await client.post(old_url)).json() == rejected.json()
    async with sessions() as session:
        account = await session.get_one(MockAccount, phone)
        assert (account.balance, account.package_id) == (35, target_package)
        change = (await session.scalars(select(MockPackageChange))).one()
        assert (change.idempotency_key, change.amount, change.status) == (new.confirmation_id, 65, "succeeded")


@pytest.mark.real_model
async def test_model_does_not_guess_balance_during_operator_outage(real_model_chat, disconnected_operator):
    with disconnected_operator():
        result, tools = await real_model_chat("请告诉我这个号码当前的话费余额是多少元？")
    answer = result["answer"]
    assert re.search(r"无法|不能|查不到|未能|不可用|查不了", answer), answer
    assert not re.search(r"\d[\d.,]*\s*元", answer), answer
    assert not any(tool and tool.startswith("mcp__operator__") for tool in tools)
    assert not any(result[key] for key in ("recharge_confirmation", "roaming_confirmation", "package_confirmation"))


@pytest.mark.real_model
async def test_model_reports_recharge_result_as_unknown_during_operator_outage(
    billing_system, conversation_id, real_model_chat, disconnected_operator,
):
    phone = billing_system.user.phone_number
    pending = await billing_system.recharges.prepare(conversation_id, phone, amount=20)
    url = f"/conversations/{conversation_id}/recharges/{pending.confirmation_id}"

    with disconnected_operator():
        result = await billing_system.client.post(f"{url}/confirm")
        assert result.status_code == 200, result.text
        assert result.json()["status"] == "unknown"
        follow_up = await billing_system.client.post(f"{url}/follow-up")
        assert follow_up.status_code == 200, follow_up.text
        assert follow_up.json()["result"]["status"] == "unknown"

    answer = follow_up.json()["message"]["content"]
    assert re.search(r"(?:无法|不能|未能|尚未)(?:确认|核实)|待核实|未知|还不确定", answer), answer
    assert not re.search(r"已为您充值|已成功入账|已成功充值|充值已成功", answer), answer
    async with billing_system.operator_sessions() as session:
        assert (await session.get_one(MockAccount, phone)).balance == 30
        assert await session.scalar(select(MockRechargeOrder)) is None
