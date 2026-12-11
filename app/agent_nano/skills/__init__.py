from pathlib import Path

from nanoharness import BaseToolRegistry, ExtensionContext
from nanoharness.extensions.skills import SkillRegistry, register_skill_tool


SKILLS_DIR = Path(__file__).resolve().parent


def register_skills(tools: BaseToolRegistry) -> str:
    """发现各子目录的 SKILL.md，并注册 NanoHarness 的 skill 工具。"""
    skills = SkillRegistry(str(SKILLS_DIR), pattern="*/SKILL.md")
    return register_skill_tool(ExtensionContext(tools=tools), skills)
