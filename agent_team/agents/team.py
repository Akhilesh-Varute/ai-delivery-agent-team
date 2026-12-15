"""The runtime agent team. Each agent has one job, the cheapest model that can
do it well, a versioned prompt file and its own slice of the team playbook."""

from __future__ import annotations

from ..config import Settings
from ..core.agent import Agent, Tool
from ..core.memory import Playbook
from ..core.telemetry import Telemetry
from ..llm.base import LLMClient
from ..prompts import load_prompt

AGENTS = ["summarizer", "planner", "analyst", "generator", "reviewer"]


def prompt_versions() -> dict[str, str]:
    return {name: load_prompt(name).version for name in AGENTS}


def build_team(
    llm: LLMClient, settings: Settings, telemetry: Telemetry, playbook: Playbook, analyst_tools: list[Tool]
) -> dict[str, Agent]:
    team: dict[str, Agent] = {}
    for name in AGENTS:
        prompt = load_prompt(name)
        # Model routing: the prompt file declares a tier; config maps tier -> model ID.
        model = settings.fast_model if prompt.model_tier == "fast" else settings.primary_model
        team[name] = Agent(
            name=name,
            role_prompt=prompt.text,
            model=model,
            llm=llm,
            telemetry=telemetry,
            playbook=playbook,
            tools=analyst_tools if name == "analyst" else [],
            temperature=prompt.temperature,
            max_tool_steps=settings.max_tool_steps,
            max_json_repairs=settings.max_json_repairs,
        )
    return team
