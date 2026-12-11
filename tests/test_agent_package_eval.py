import re

import pytest
from sqlalchemy import select

from app.operator.db.models import MockAccount, MockPackageChange, MockRechargeOrder


@pytest.mark.real_model
@pytest.mark.asyncio
@pytest.mark.parametrize("select_by", ["ordinal", "id"])
async def test_model_can_resume_package_after_recharge(
    billing_system, conversation_id, operator_discovery, real_model_chat, select_by,
):
    client = billing_system.client
    route = f"/conversations/{conversation_id}"
    chat = real_model_chat

    async def post(path):
        response = await client.post(f"{route}/{path}")
        assert response.status_code == 200, (path, response.text)
        return response.json()

    async def account_state():
        async with billing_system.operator_sessions() as session:
            account = await session.get_one(MockAccount, billing_system.user.phone_number)
            return account.balance, account.package_id

    old_package = billing_system.old_package
    target_package = billing_system.target_package
    if select_by == "ordinal":
        choices, tools = await chat("我想换套餐。请查余额和当前套餐，再按价格从高到低列出可办套餐，带上套餐编号。")
        assert tools and tools[0] == "skill", tools
        assert {"list_packages", "get_account_by_phone_number", "get_package"} <= {name for name, _ in operator_discovery}
        assert all(value in choices["answer"] for value in (old_package, target_package, "30")), choices["answer"]
        assert choices["package_confirmation"] is None
        question = "帮我办理列表里的第一个套餐。"
    else:
        question = f"帮我办理套餐 {target_package}。"

    selection, tools = await chat(question)
    first = selection["package_confirmation"]
    assert first and first["package_id"] == target_package and first["amount"] == 60, selection["answer"]
    assert "prepare_package_change" in tools
    assert await account_state() == (30, old_package)
    first_route = f"packages/{first['confirmation_id']}"
    result = await post(f"{first_route}/confirm")
    assert (result["status"], result["shortfall"]) == ("insufficient_balance", 30)
    follow_up = (await post(f"{first_route}/follow-up"))["message"]["content"]
    assert "30" in follow_up and "充值" in follow_up, follow_up
    assert await account_state() == (30, old_package)
    print("选套餐，余额不足并询问充值：通过")

    recharge_choice, tools = await chat("给我充30元。")
    recharge = recharge_choice["recharge_confirmation"]
    assert recharge and recharge["amount"] == 30, recharge_choice["answer"]
    assert "prepare_recharge" in tools
    assert await account_state() == (30, old_package)
    recharge_route = f"recharges/{recharge['confirmation_id']}"
    assert (await post(f"{recharge_route}/confirm"))["status"] == "succeeded"
    follow_up = (await post(f"{recharge_route}/follow-up"))["message"]["content"]
    assert "套餐" in follow_up and re.search(r"继续|续办", follow_up), follow_up
    assert await account_state() == (60, old_package)
    print("明确充值金额，确认入账后询问续办：通过")

    renewal, tools = await chat("那就继续办理吧。")
    renewed = renewal["package_confirmation"]
    assert renewed and renewed["package_id"] == target_package, renewal["answer"]
    assert renewed["confirmation_id"] != first["confirmation_id"] and "prepare_package_change" in tools
    assert await account_state() == (60, old_package)
    confirmed = await post(f"packages/{renewed['confirmation_id']}/confirm")
    assert (confirmed["status"], confirmed["balance"]) == ("succeeded", 0)
    assert await account_state() == (0, target_package)
    async with billing_system.operator_sessions() as session:
        orders = (await session.scalars(select(MockRechargeOrder))).all()
        changes = (await session.scalars(select(MockPackageChange).where(MockPackageChange.status == "succeeded"))).all()
        assert len(orders) == len(changes) == 1
    print("重新确认原套餐，且只入账、扣款各一次：通过")
