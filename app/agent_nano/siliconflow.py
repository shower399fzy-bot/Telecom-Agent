import json
from dataclasses import dataclass

from nanoharness import LLMResponse, TokenUsage, ToolCall
from nanoharness.components.llm import OpenAIChatProvider


@dataclass
class _ToolCallParts:
    call_id: str | None = None
    name: str = ""
    arguments: str = ""

    def build(self) -> ToolCall:
        arguments = json.loads(self.arguments or "{}")
        if not isinstance(arguments, dict):
            raise ValueError("工具参数必须是 JSON 对象")
        return ToolCall(name=self.name, arguments=arguments, call_id=self.call_id)


class SiliconFlowChatProvider(OpenAIChatProvider):
    def chat(self, messages, tools=None) -> LLMResponse:
        """在后端收齐流式内容，保留非流式接口偶尔遗漏的工具调用。"""
        arguments = dict(self.request_options)
        arguments.update(model=self.model, messages=messages, stream=True)
        if tools:
            arguments["tools"] = tools

        content: list[str] = []
        calls: dict[int, _ToolCallParts] = {}
        finish_reason = None
        usage = None
        model = self.model
        with self.client.chat.completions.create(**arguments) as stream:
            for chunk in stream:
                model = chunk.model or model
                if chunk.usage is not None:
                    usage = TokenUsage(
                        input_tokens=chunk.usage.prompt_tokens,
                        output_tokens=chunk.usage.completion_tokens,
                        total_tokens=chunk.usage.total_tokens,
                    )
                if not chunk.choices:
                    continue
                choice = chunk.choices[0]
                finish_reason = choice.finish_reason or finish_reason
                delta = choice.delta
                if delta.content:
                    content.append(delta.content)
                for call in delta.tool_calls or []:
                    parts = calls.setdefault(call.index, _ToolCallParts())
                    parts.call_id = call.id or parts.call_id
                    if call.function:
                        parts.name += call.function.name or ""
                        parts.arguments += call.function.arguments or ""

        return LLMResponse(
            content="".join(content), tool_calls=[calls[index].build() for index in sorted(calls)] or None,
            model=model, finish_reason=finish_reason, usage=usage,
        )
