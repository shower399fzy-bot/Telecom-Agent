"""服务商客户端"""
from urllib.parse import quote

import httpx
from app.config import get_settings


class TelecomClient:
    def __init__(self):
        settings = get_settings()
        self._client = httpx.AsyncClient(
            base_url=str(settings.telecom_api_base_url),
            timeout=5.0,
            trust_env=False,
        )

    async def get_line(self, line_id: str) -> dict:
        response = await self._client.get(f"/lines/{line_id}")
        response.raise_for_status()
        return response.json()

    async def get_line_by_phone_number(self, phone_number: str) -> dict:
        """用手机号查询线路，支持带国际区号的号码。"""
        response = await self._client.get(f"/lines/phone/{quote(phone_number, safe='')}")
        response.raise_for_status()
        return response.json()

    async def enable_roaming(self, line_id: str, idempotency_key: str) -> dict:
        response = await self._client.post(
            f"/lines/{line_id}/roaming/enable",
            json={"idempotency_key": idempotency_key},
        )
        response.raise_for_status()
        return response.json()

    async def disable_roaming(self, line_id: str, idempotency_key: str) -> dict:
        response = await self._client.post(
            f"/lines/{line_id}/roaming/disable",
            json={"idempotency_key": idempotency_key},
        )
        response.raise_for_status()
        return response.json()

    async def health(self) -> dict:
        response = await self._client.get("/health")
        response.raise_for_status()
        return response.json()

    async def create_account(self, line_id: str, customer_name: str) -> dict:
        response = await self._client.post(
            "/accounts",
            json={"line_id": line_id, "customer_name": customer_name},
        )
        response.raise_for_status()
        return response.json()

    async def get_account_by_line_id(self, line_id: str) -> dict:
        response = await self._client.get(f"/lines/{line_id}/account")
        response.raise_for_status()
        return response.json()

    async def get_account_by_id(self, account_id: str) -> dict:
        response = await self._client.get(f"/accounts/{account_id}")
        response.raise_for_status()
        return response.json()

    async def create_recharge_order(self, account_id: str, amount: int, idempotency_key: str) -> dict:
        response = await self._client.post(
            f"/accounts/{account_id}/orders",
            json={"amount": amount, "idempotency_key": idempotency_key},
        )
        response.raise_for_status()
        return response.json()

    async def get_operation(self, operation_id: str) -> dict:
        response = await self._client.get(f"/operations/{operation_id}")
        response.raise_for_status()
        return response.json()

    async def get_operation_by_key(self, idempotency_key: str) -> dict:
        response = await self._client.get(
            "/operation-lookup",
            params={"idempotency_key": idempotency_key},
        )
        response.raise_for_status()
        return response.json()

    async def get_order_by_key(self, idempotency_key: str) -> dict:
        response = await self._client.get(
            "/order-lookup",
            params={"idempotency_key": idempotency_key},
        )
        response.raise_for_status()
        return response.json()

    async def get_order_by_id(self, order_id: str) -> dict:
        response = await self._client.get(f"/orders/{order_id}")
        response.raise_for_status()
        return response.json()

    async def list_orders_by_account_id(self, account_id: str) -> list[dict]:
        response = await self._client.get(f"/accounts/{account_id}/orders")
        response.raise_for_status()
        return response.json()

    async def list_packages(self) -> list[dict]:
        """查询运营商当前提供的所有套餐。"""
        response = await self._client.get("/packages")
        response.raise_for_status()
        return response.json()

    async def get_package(self, package_id: str) -> dict:
        response = await self._client.get(f"/packages/{quote(package_id, safe='')}")
        response.raise_for_status()
        return response.json()

    async def change_package(
        self, phone_number: str, package_id: str, previous_package_id: str | None, amount: int, idempotency_key: str,
    ) -> dict:
        response = await self._client.post(
            f"/accounts/{quote(phone_number, safe='')}/package",
            json={
                "package_id": package_id, "previous_package_id": previous_package_id,
                "amount": amount, "idempotency_key": idempotency_key,
            },
        )
        response.raise_for_status()
        return response.json()

    async def get_package_change(self, idempotency_key: str) -> dict:
        response = await self._client.get(f"/package-changes/{quote(idempotency_key, safe='')}")
        response.raise_for_status()
        return response.json()

    async def close(self) -> None:
        await self._client.aclose()
