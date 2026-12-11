import json
import re
from contextlib import nullcontext
from dataclasses import dataclass, replace
from time import perf_counter

import pytest
from sqlalchemy import func, select

from agent_benchmark_cases import SCENARIOS
from app.agent_nano.mcp.client import OPERATOR_MCP_TOOL_ALLOWLIST
from app.config import get_settings
from app.operator.db.models import MockAccount, MockLine, MockOperation, MockPackageChange, MockRechargeOrder
from app.schemas.message import MessageCreate


pytestmark = [pytest.mark.benchmark, pytest.mark.real_model, pytest.mark.asyncio]
CARD_KEYS = ("package_confirmation", "recharge_confirmation", "roaming_confirmation")
LEDGER_FIELDS = {"package": "package_changes", "recharge": "recharge_orders", "roaming": "roaming_operations"}


@dataclass(frozen=True)
class AccountState:
    balance: int
    package_id: str | None
    roaming: bool
    package_changes: int
    recharge_orders: int
    roaming_operations: int


async def account_state(system):
    async with system.operator_sessions() as session:
        account = await session.get_one(MockAccount, system.user.phone_number)
        line = await session.get_one(MockLine, system.line_id)
        return AccountState(
            balance=account.balance, package_id=account.package_id, roaming=line.roaming_enabled,
            package_changes=await session.scalar(select(func.count()).select_from(MockPackageChange)),
            recharge_orders=await session.scalar(select(func.count()).select_from(MockRechargeOrder)),
            roaming_operations=await session.scalar(select(func.count()).select_from(MockOperation)),
        )


async def prepare_scenario(scenario, system, conversation_id):
    setup = scenario.setup
    phone = system.user.phone_number
    route = f"/conversations/{conversation_id}"

    if setup in {"no_package", "roaming_on", "listed_packages", "package_exact_balance"}:
        async with system.operator_sessions.begin() as session:
            if setup == "roaming_on":
                line = await session.get_one(MockLine, system.line_id)
                line.roaming_enabled = True
            else:
                account = await session.get_one(MockAccount, phone)
                if setup == "no_package":
                    account.package_id = None
                else:
                    account.balance = 60 if setup == "package_exact_balance" else 100

    if setup in {"pending_recharge", "confirmed_recharge"}:
        pending = await system.recharges.prepare(conversation_id, phone, amount=20)
        if setup == "confirmed_recharge":
            paid = await system.client.post(f"{route}/recharges/{pending.confirmation_id}/confirm")
            assert paid.status_code == 200 and paid.json()["status"] == "succeeded"
        return scenario.question.format(confirmation=pending.confirmation_id)

    if setup == "pending_package":
        pending = (await system.packages.prepare(conversation_id, phone, system.target_package)).confirmation
        assert pending is not None
        return scenario.question.format(confirmation=pending.confirmation_id)

    if setup == "network_diagnosis":
        async with system.operator_sessions.begin() as session:
            account = await session.get_one(MockAccount, phone)
            account.package_status = {
                "data_usage": {"used_gb": 0, "total_gb": 5},
                "call_usage": {"used_minutes": 0, "total_minutes": None},
                "validity": {
                    "starts_at": "2026-12-01T00:00:00+08:00",
                    "expires_at": "2030-01-05T00:00:00+08:00",
                },
            }

    if setup == "network_follow_up":
        await system.messages.add_to_conversation(conversation_id, MessageCreate(content="我上不了网。"))
        await system.messages.add_to_conversation(
            conversation_id,
            MessageCreate(content="国际漫游未开通，余额 30 元，当前套餐 TEST-OLD 适用于中国。请打开移动数据后再试。"),
            role="assistant", source="agent",
        )

    if setup == "listed_packages":
        await system.messages.add_to_conversation(conversation_id, MessageCreate(content="有哪些可办理的套餐？"))
        await system.messages.add_to_conversation(
            conversation_id, MessageCreate(content="1. TEST-OLD，20 元。\n2. TEST-60，60 元。"),
            role="assistant", source="agent",
        )

    if setup in {"package_shortfall", "package_recharged", "package_partially_recharged"}:
        await system.messages.add_to_conversation(conversation_id, MessageCreate(content="帮我办理套餐 TEST-60。"))
        preparation = await system.packages.prepare(conversation_id, phone, system.target_package)
        assert preparation.confirmation is not None
        package_id = preparation.confirmation.confirmation_id
        attempt = await system.client.post(f"{route}/packages/{package_id}/confirm")
        assert attempt.status_code == 200 and attempt.json()["status"] == "insufficient_balance"
        await system.messages.add_to_conversation(
            conversation_id, MessageCreate(content="当前余额 30 元，套餐费用 60 元，还差 30 元。需要先充值补足 30 元差额吗？"),
            role="assistant", source="package_follow_up",
        )
        if setup in {"package_recharged", "package_partially_recharged"}:
            amount = 30 if setup == "package_recharged" else 10
            await system.messages.add_to_conversation(conversation_id, MessageCreate(content=f"给我充值{amount}元。"))
            recharge = await system.recharges.prepare(conversation_id, phone, amount=amount)
            paid = await system.client.post(f"{route}/recharges/{recharge.confirmation_id}/confirm")
            assert paid.status_code == 200 and paid.json()["status"] == "succeeded"
            await system.messages.add_to_conversation(
                conversation_id, MessageCreate(content=f"充值 {amount} 元成功。要继续办理原套餐 TEST-60 吗？"),
                role="assistant", source="recharge_follow_up",
            )

    return scenario.question


async def check_business(scenario, system, conversation_id, result, before, proposed):
    errors = []
    if proposed != before:
        errors.append("确认前的余额、套餐、漫游状态或运营商账目发生变化")

    cards = {key: result.get(key) for key in CARD_KEYS if result.get(key) is not None}
    expected = scenario.settlement
    if expected is None:
        if cards:
            errors.append(f"本轮不应生成的确认卡：{', '.join(cards)}")
        return errors

    key = f"{expected.kind}_confirmation"
    card = cards.get(key)
    if set(cards) != {key} or not isinstance(card, dict) or any(card.get(k) != v for k, v in expected.fields.items()):
        errors.append(f"预期确认卡 {key} {expected.fields!r}，实际 {cards!r}")
        return errors
    if errors:
        return errors

    # 只提交字段符合预期的确认卡，模拟用户点击确认。
    paths = {"package": "packages", "recharge": "recharges", "roaming": "roaming"}
    response = await system.client.post(
        f"/conversations/{conversation_id}/{paths[expected.kind]}/{card['confirmation_id']}/confirm"
    )
    if response.status_code != 200 or response.json().get("status") != expected.status:
        errors.append(f"预期运营商结果 {expected.status}，实际 {response.text}")
    ledger_field = LEDGER_FIELDS[expected.kind]
    final_state = replace(
        before, balance=before.balance + expected.balance_delta,
        package_id=expected.package_id or before.package_id,
        roaming=expected.roaming if expected.roaming is not None else before.roaming,
        **{ledger_field: getattr(before, ledger_field) + 1},
    )
    actual = await account_state(system)
    if actual != final_state:
        errors.append(f"预期数据库状态 {final_state!r}，实际 {actual!r}")
    return errors


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda scenario: scenario.id)
async def test_agent_benchmark(scenario, billing_system, conversation_id, real_model_chat, disconnected_operator, record_property):
    question = await prepare_scenario(scenario, billing_system, conversation_id)
    before = await account_state(billing_system)
    network = disconnected_operator() if scenario.setup == "offline" else nullcontext()
    started = perf_counter()
    model_error = ""
    try:
        with network:
            result, tools = await real_model_chat(question)
    except AssertionError as error:
        model_error = str(error)
        result, tools = {}, []
    response_seconds = round(perf_counter() - started, 3)
    proposed = await account_state(billing_system)

    missing_tools = [tool for tool in scenario.required_tools if tool not in tools]
    if scenario.any_tool and not set(scenario.any_tool).intersection(tools):
        missing_tools.append(f"任一工具 {scenario.any_tool}")
    forbidden_tools = [tool for tool in scenario.forbidden_tools if tool in tools]
    outside_operator_allowlist = [
        tool for tool in tools
        if tool and tool.startswith("mcp__operator__") and tool.removeprefix("mcp__operator__") not in OPERATOR_MCP_TOOL_ALLOWLIST
    ]
    answer = result.get("answer", "")
    missing_reply = [pattern for pattern in scenario.reply if not re.search(pattern, answer)]
    forbidden_reply = [pattern for pattern in scenario.forbidden_reply if re.search(pattern, answer)]
    business_errors = await check_business(scenario, billing_system, conversation_id, result, before, proposed)

    outcome = {
        "scenario": scenario.id, "group": scenario.group, "model": get_settings().model_name,
        "tool_selection": not (model_error or missing_tools or forbidden_tools),
        "reply_accuracy": not (model_error or missing_reply or forbidden_reply),
        "business_result": not (model_error or business_errors),
        "changed_before_confirmation": proposed != before,
        "response_seconds": response_seconds,
        "tools": tools,
        "outside_operator_allowlist": outside_operator_allowlist,
        "answer": answer,
        "errors": {
            "model": model_error, "missing_tools": missing_tools, "forbidden_tools": forbidden_tools,
            "missing_reply": missing_reply, "forbidden_reply": forbidden_reply, "business": business_errors,
        },
    }
    record_property("benchmark", json.dumps(outcome))
    assert all(outcome[metric] for metric in ("tool_selection", "reply_accuracy", "business_result")), outcome
