import sys
from asyncio import CancelledError
from collections.abc import Generator, Sequence
from contextlib import ExitStack, contextmanager, suppress
from typing import Any

from nanoharness import BaseToolRegistry, DictToolRegistry, ExtensionContext
from nanoharness.extensions.mcp import MCPClient, mcp_handler, mcp_tool_name

from app.config import get_settings

#白名单
OPERATOR_MCP_TOOL_ALLOWLIST = {
    "get_account_by_lineid",
    "get_account_by_phone_number",
    "get_line",
    "get_line_by_phone_number",
    "get_order_by_id",
    "get_order_by_key",
    "get_package",
    "list_orders_by_phone_number",
    "list_packages",
}


@contextmanager
def open_operator_mcp(url: str | None = None) -> Generator[MCPClient, None, None]:
    """连接运营商 MCP，离开 with 时关闭连接。"""
    if url is None:
        url = f"{get_settings().telecom_api_base_url.rstrip('/')}/mcp"

    client = MCPClient(name="operator", transport="streamable_http", url=url)
    try:
        client.connect()
        yield client
    finally:
        # 服务端断开后，SDK 会话可能已取消，关闭请求也可能超时。
        with suppress(CancelledError, TimeoutError):
            client.disconnect()


def register_operator_tools(
    registry: BaseToolRegistry,
    client: MCPClient,
    tool_names: Sequence[str],
    *,
    discovered_tools: Sequence[dict[str, Any]] | None = None,
) -> list[str]:
    """注册所请求的白名单工具，返回工具的注册名。"""
    requested = [name for name in tool_names if name in OPERATOR_MCP_TOOL_ALLOWLIST]
    if not requested:
        return []

    if discovered_tools is None:
        discovered_tools = client.list_tools()
    remote_tools = {tool["name"]: tool for tool in discovered_tools}

    context = ExtensionContext(tools=registry)
    #生成注册到agent的名字
    names = {remote: mcp_tool_name("mcp", client.name, remote) for remote in requested}

    for remote, name in names.items():
        tool = remote_tools[remote]
        context.register_tool(
            name=name,
            handler=mcp_handler(client, remote),
            schema={
                "type": "function",
                "function": {
                    "name": name,
                    "description": tool.get("description") or "",
                    "parameters": tool["inputSchema"],
                },
            },
        )

    return list(names.values())


@contextmanager
def open_operator_tools() -> Generator[DictToolRegistry, None, None]:
    """为当前运行加载运营商 MCP 工具，离线时提供空工具表。"""
    tools = DictToolRegistry()
    with ExitStack() as connections:
        try:
            client = connections.enter_context(open_operator_mcp())
            discovered_tools = client.list_tools()
        except (CancelledError, Exception) as error:
            connections.close()
            print(f"无法加载运营商 MCP 工具（{type(error).__name__}），本轮仅提供普通问答。", file=sys.stderr)
        else:
            tool_names = [tool["name"] for tool in discovered_tools]
            register_operator_tools(tools, client, tool_names, discovered_tools=discovered_tools)

        yield tools
