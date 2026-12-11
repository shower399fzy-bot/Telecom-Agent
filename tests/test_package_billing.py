import pytest
from sqlalchemy import select

from app.operator.db.models import MockAccount, MockPackageChange, MockRechargeOrder


@pytest.mark.asyncio
async def test_package_change_after_recharge_and_repeated_confirmations(billing_system, conversation_id):
    client = billing_system.client
    packages = billing_system.packages
    operator_sessions = billing_system.operator_sessions
    phone_number = billing_system.user.phone_number
    old_package, target_package = billing_system.old_package, billing_system.target_package
    base = f"/conversations/{conversation_id}"

    async def confirm(business, confirmation_id):
        response = await client.post(f"{base}/{business}/{confirmation_id}/confirm")
        assert response.status_code == 200, response.text
        return response.json()

    async def account_state():
        async with operator_sessions() as session:
            account = await session.get_one(MockAccount, phone_number)
            return account.balance, account.package_id

    # 先直接调用 Agent 工具使用的业务服务，控制套餐选择与充值金额。
    first = (await packages.prepare(conversation_id, phone_number, target_package)).confirmation
    assert first is not None and first.amount == 60
    assert await account_state() == (30, old_package)
    async with operator_sessions() as session:
        assert await session.get(MockPackageChange, first.confirmation_id) is None

    insufficient = await confirm("packages", first.confirmation_id)
    assert (insufficient["status"], insufficient["balance"], insufficient["shortfall"]) == (
        "insufficient_balance", 30, 30,
    )
    assert await account_state() == (30, old_package)
    assert await packages.package_waiting_for_recharge(conversation_id, phone_number) == target_package

    recharge = await billing_system.recharges.prepare(conversation_id, phone_number, amount=30)
    assert await account_state() == (30, old_package)
    credited = await confirm("recharges", recharge.confirmation_id)
    assert (credited["status"], credited["amount"]) == ("succeeded", 30)
    assert await account_state() == (60, old_package)
    assert await confirm("recharges", recharge.confirmation_id) == credited
    assert await confirm("packages", first.confirmation_id) == insufficient
    assert await account_state() == (60, old_package)

    renewed = (await packages.prepare(conversation_id, phone_number)).confirmation
    assert renewed is not None and renewed.confirmation_id != first.confirmation_id
    assert (renewed.package_id, renewed.previous_package_id, renewed.amount) == (target_package, old_package, 60)
    assert await account_state() == (60, old_package)
    async with operator_sessions() as session:
        assert await session.get(MockPackageChange, renewed.confirmation_id) is None

    activated = await confirm("packages", renewed.confirmation_id)
    assert (activated["status"], activated["package_id"], activated["balance"]) == ("succeeded", target_package, 0)
    assert await confirm("packages", renewed.confirmation_id) == activated
    assert await account_state() == (0, target_package)

    async with operator_sessions() as session:
        orders = (await session.scalars(select(MockRechargeOrder))).all()
        assert [(order.idempotency_key, order.status, order.amount) for order in orders] == [
            (recharge.confirmation_id, "succeeded", 30),
        ]
        changes = (await session.scalars(select(MockPackageChange))).all()
        assert {change.idempotency_key: (change.status, change.amount, change.balance) for change in changes} == {
            first.confirmation_id: ("insufficient_balance", 60, 30),
            renewed.confirmation_id: ("succeeded", 60, 0),
        }
