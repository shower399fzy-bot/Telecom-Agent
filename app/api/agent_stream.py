import asyncio
import json
import logging
import re
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import suppress

from anyio import CancelScope
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from nanoharness import EventSinkProtocol, EventType, HarnessEvent
from pydantic import BaseModel
from starlette.types import Send

from app.services.base import RecordNotFoundError, StateConflictError


logger = logging.getLogger(__name__)
_progress_types = {
    EventType.MODEL_REQUESTED: "model",
    EventType.TOOL_EXECUTION_STARTED: "tool_started",
    EventType.TOOL_COMPLETED: "tool_completed",
    EventType.TOOL_FAILED: "tool_failed",
    EventType.TOOL_DENIED: "tool_blocked",
    EventType.TOOL_BLOCKED: "tool_blocked",
}


class _AgentEventSink:
    def __init__(self, queue: asyncio.Queue[tuple[str, dict]]):
        self.queue = queue
        self.loop = asyncio.get_running_loop()

    def publish(self, event: HarnessEvent) -> None:
        kind = _progress_types.get(event.type)
        if kind is None:
            return

        # 只发送进度和工具名，避免把模型输入、工具参数和返回值暴露到页面。
        progress = {"kind": kind, "sequence": event.sequence}
        if kind != "model":
            payload_key = "request" if kind == "tool_started" else "execution"
            name = event.data[payload_key]["name"]
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}", name):
                progress["tool"] = name
        self.loop.call_soon_threadsafe(self.queue.put_nowait, ("progress", progress))


class _AgentStreamResponse(StreamingResponse):
    body_iterator: AsyncGenerator[str, None]

    async def stream_response(self, send: Send) -> None:
        try:
            await super().stream_response(send)
        finally:
            # 客户端断开时关闭生成器，回收处理任务。
            with CancelScope(shield=True):
                await self.body_iterator.aclose()


def stream_agent(operation: Callable[[EventSinkProtocol], Awaitable[BaseModel]]) -> StreamingResponse:
    async def events() -> AsyncGenerator[str, None]:
        queue: asyncio.Queue[tuple[str, dict]] = asyncio.Queue()
        sink = _AgentEventSink(queue)

        async def run() -> None:
            try:
                result = await operation(sink)
                queue.put_nowait(("result", result.model_dump(mode="json")))
            except HTTPException as error:
                queue.put_nowait(("error", {"status": error.status_code, "detail": error.detail}))
            except (RecordNotFoundError, StateConflictError) as error:
                status = 404 if isinstance(error, RecordNotFoundError) else 409
                queue.put_nowait(("error", {"status": status, "detail": str(error)}))
            except Exception:
                logger.exception("Agent 事件流执行失败")
                queue.put_nowait(("error", {"status": 500, "detail": "客服服务暂时无法处理此请求。"}))

        task = asyncio.create_task(run())
        try:
            while True:
                try:
                    kind, data = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
                if kind != "progress":
                    break
        finally:
            task.cancel()
            with CancelScope(shield=True), suppress(asyncio.CancelledError):
                await task

    return _AgentStreamResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
