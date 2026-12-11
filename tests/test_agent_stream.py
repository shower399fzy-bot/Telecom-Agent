import asyncio
import json

import pytest
from nanoharness import EventType, HarnessEvent
from pydantic import BaseModel
from starlette.requests import ClientDisconnect


class Reply(BaseModel):
    answer: str


def model_requested():
    return HarnessEvent(run_id="test-run", session_id="test-session", sequence=0, type=EventType.MODEL_REQUESTED)


async def no_receive():
    pytest.fail("ASGI 2.4 的发送测试不需要接收请求体")


@pytest.mark.asyncio
async def test_progress_is_sent_while_the_operation_is_still_running(isolated_service_settings):
    from app.api.agent_stream import stream_agent

    release = asyncio.Event()
    outgoing = asyncio.Queue()

    async def operation(sink):
        sink.publish(model_requested())
        await release.wait()
        return Reply(answer="完成")

    response = stream_agent(operation)
    scope = {"type": "http", "asgi": {"spec_version": "2.4"}}
    async with asyncio.TaskGroup() as group:
        group.create_task(response(scope, no_receive, outgoing.put))
        async with asyncio.timeout(5):
            assert (await outgoing.get())["status"] == 200
            progress = await outgoing.get()
            assert progress["more_body"]
            event, data = progress["body"].decode().splitlines()[:2]
            assert event == "event: progress" and json.loads(data.removeprefix("data: "))["kind"] == "model"
            assert not release.is_set() and outgoing.empty()

            release.set()
            result = await outgoing.get()
            event, data = result["body"].decode().splitlines()[:2]
            assert event == "event: result" and json.loads(data.removeprefix("data: ")) == {"answer": "完成"}
            assert (await outgoing.get())["more_body"] is False


@pytest.mark.asyncio
async def test_client_disconnect_cancels_the_running_operation(isolated_service_settings):
    from app.api.agent_stream import stream_agent

    stopped = asyncio.Event()

    async def operation(sink):
        try:
            sink.publish(model_requested())
            await asyncio.Future()
        finally:
            stopped.set()

    async def send(message):
        if message["type"] == "http.response.body":
            raise OSError("模拟客户端断开")

    response = stream_agent(operation)
    scope = {"type": "http", "asgi": {"spec_version": "2.4"}}
    async with asyncio.timeout(5):
        with pytest.raises(ClientDisconnect):
            await response(scope, no_receive, send)
    assert stopped.is_set()
