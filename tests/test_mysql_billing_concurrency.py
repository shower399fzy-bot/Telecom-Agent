import asyncio
import os
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.operator.db.models import MockAccount, MockBase, MockPackage, MockPackageChange, MockRechargeOrder
from app.operator.schemas.package import PackageChangeRequest
from app.operator.services.accounts import AccountService
from app.operator.services.errors import PackageChangeConflictError
from app.operator.services.packages import PackageService


pytestmark = [pytest.mark.mysql, pytest.mark.asyncio]


@pytest_asyncio.fixture
async def mysql_sessions():
    test_url = os.environ.get("TELECOM_TEST_MYSQL_URL")
    if not test_url:
        pytest.skip("设置 TELECOM_TEST_MYSQL_URL 后才运行 MySQL 并发测试")
    url = make_url(test_url)
    if url.drivername != "mysql+asyncmy" or url.database != "telecom_concurrency_test":
        pytest.fail("请使用 mysql+asyncmy 和独立的 telecom_concurrency_test 测试库")

    engine = create_async_engine(url, pool_size=8, max_overflow=0, connect_args={"connect_timeout": 5})
    try:
        async with engine.begin() as connection:
            await connection.run_sync(MockBase.metadata.create_all)
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def mysql_wallet(mysql_sessions):
    suffix = uuid4().hex[:12]
    old_package, first_package, second_package = (f"{prefix}-{suffix}" for prefix in ("old", "first", "second"))
    account = MockAccount(phone_number=f"test-{suffix}", line_id=f"line-{suffix}", customer_name="并发测试",
                          balance=60, package_id=old_package)
    async with mysql_sessions.begin() as session:
        session.add_all([
            MockPackage(package_id=package_id, package_price=price, package_detail="10 GB 流量",
                        package_type="domestic", supported_regions=["中国"])
            for package_id, price in ((old_package, 20), (first_package, 60), (second_package, 60))
        ])
        await session.flush()
        session.add(account)
    return account, first_package, second_package


async def test_concurrent_recharge_and_package_retries_update_the_balance_once(mysql_sessions, mysql_wallet):
    wallet, new_package, _ = mysql_wallet
    recharge_key, package_key = uuid4().hex, uuid4().hex
    accounts = AccountService(mysql_sessions)
    packages = PackageService(mysql_sessions)
    request = PackageChangeRequest(
        package_id=new_package, previous_package_id=wallet.package_id, amount=60, idempotency_key=package_key,
    )
    # 充值和套餐扣款同时发生，每个操作还携带相同的幂等键重试三次。
    async with asyncio.timeout(20):
        recharges, changes = await asyncio.gather(
            asyncio.gather(*(accounts.recharge(wallet.phone_number, 30, recharge_key) for _ in range(4))),
            asyncio.gather(*(packages.change_package(wallet.phone_number, request) for _ in range(4))),
        )

    assert len({order.recharge_id for order in recharges}) == 1
    assert {order.status for order in recharges} == {"succeeded"}
    assert {(change.idempotency_key, change.status) for change in changes} == {(package_key, "succeeded")}
    async with mysql_sessions() as session:
        account = await session.get_one(MockAccount, wallet.phone_number)
        assert (account.balance, account.package_id) == (30, new_package)
        orders = await session.scalars(select(MockRechargeOrder).where(MockRechargeOrder.account_line_id == account.line_id))
        records = await session.scalars(select(MockPackageChange).where(MockPackageChange.phone_number == account.phone_number))
        assert [(order.idempotency_key, order.amount) for order in orders] == [(recharge_key, 30)]
        assert [(record.idempotency_key, record.amount, record.status) for record in records] == [
            (package_key, 60, "succeeded"),
        ]


async def test_concurrent_different_package_requests_only_one_can_charge(mysql_sessions, mysql_wallet):
    wallet, first_package, second_package = mysql_wallet
    packages = PackageService(mysql_sessions)
    requests = [
        PackageChangeRequest(package_id=package_id, previous_package_id=wallet.package_id,
                             amount=60, idempotency_key=uuid4().hex)
        for package_id in (first_package, second_package)
    ]

    async with asyncio.timeout(20):
        results = await asyncio.gather(
            *(packages.change_package(wallet.phone_number, request) for request in requests),
            return_exceptions=True,
        )

    successes = [result for result in results if isinstance(result, MockPackageChange)]
    failures = [result for result in results if isinstance(result, PackageChangeConflictError)]
    assert len(successes) == len(failures) == 1, results
    successful = successes[0]
    assert successful.status == "succeeded"
    async with mysql_sessions() as session:
        account = await session.get_one(MockAccount, wallet.phone_number)
        assert (account.balance, account.package_id) == (0, successful.package_id)
        records = await session.scalars(select(MockPackageChange).where(MockPackageChange.phone_number == account.phone_number))
        assert [(record.idempotency_key, record.amount, record.status) for record in records] == [
            (successful.idempotency_key, 60, "succeeded"),
        ]
