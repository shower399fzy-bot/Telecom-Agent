from pathlib import Path
from urllib.parse import urlsplit

from nanoharness import (
    BaseStateStore,
    BaseToolRegistry,
    NanoEngine,
    PromptManager,
    SimpleContextManager,
    SimpleHookManager,
    TraceEvaluator,
)
from nanoharness.components.llm import OpenAIChatProvider

from app.agent_nano.skills import register_skills
from app.agent_nano.siliconflow import SiliconFlowChatProvider
from app.config import get_settings


def build_engine(
    tools: BaseToolRegistry, *, state: BaseStateStore, system_prompt: str | None = None,
) -> NanoEngine:
    settings = get_settings()
    base_dir = Path(__file__).resolve().parent
    if system_prompt is None:
        prompts = PromptManager.from_file(str(base_dir / "prompts" / "system.yaml"))
        system_prompt = prompts.get("system.default")
        register_skills(tools)
    hostname = urlsplit(settings.model_base_url).hostname or ""
    provider = OpenAIChatProvider
    if hostname.endswith((".siliconflow.cn", ".siliconflow.com")) and settings.model_name == "deepseek-ai/DeepSeek-V4.1-Flash":
        provider = SiliconFlowChatProvider

    return NanoEngine(
        llm_client=provider(
            model=settings.model_name,
            base_url=settings.model_base_url,
            api_key=settings.model_api_key.get_secret_value(),
        ),
        tools=tools,
        context=SimpleContextManager(system_prompt=system_prompt),
        state=state,
        hooks=SimpleHookManager(),
        evaluator=TraceEvaluator(),
    )
