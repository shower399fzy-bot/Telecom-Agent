from fastapi import FastAPI
from fastapi.routing import iter_route_contexts
from fastmcp import FastMCP
from mcp.types import ToolAnnotations

#只读描述
def _set_tool_annotations(route, tool):
    tool.annotations = ToolAnnotations(readOnlyHint=route.method.upper() == "GET")


def create_mcp_app(app: FastAPI):
    names = {
        route.operation_id or route.unique_id: route.name
        for route in iter_route_contexts(app.routes)
        if getattr(route, "include_in_schema", False) and hasattr(route, "unique_id")#排除fastapi自动注册的路由
    }
    mcp = FastMCP.from_fastapi(
        app,
        name="模拟运营商",
        mcp_names=names,
        mcp_component_fn=_set_tool_annotations,
    )
    return mcp.http_app(path="/mcp", transport="streamable-http", stateless_http=True, json_response=True)
