"""The support agent: a bounded tool loop around a model, with explicit break conditions.

Loop (inside core Agent.run): model -> tool call -> tool result -> model ... until
  BREAK 1  model answers without a tool call (normal finish)
  BREAK 2  max_tool_steps reached            -> safe fallback: escalate to a human
  BREAK 3  >= MAX_BLOCKED tool refusals      -> stop acting, escalate to a human
  BREAK 4  verifier rejects the reply twice  -> escalate (one repair attempt in between)
Every break ends in a defined, safe outcome. The loop never ends in "silence".
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agent_team.core.agent import Agent, LoopLimitReached, Tool
from agent_team.core.telemetry import Telemetry

from .runners import POLICY
from .shop import Shop
from .verify import verify

PROMPT_PATH = Path(__file__).parent / "prompts" / "support_agent.md"
MAX_BLOCKED = 2
MAX_TOOL_STEPS = 6
MAX_VERIFY_RETRIES = 1
FALLBACK_REPLY = "I'm passing this to a human colleague who will follow up with you shortly."


def prompt_version() -> str:
    first = PROMPT_PATH.read_text().splitlines()[0]
    return first.split("version:")[1].replace("-->", "").strip()


class SupportAgent:
    name = "support_agent"

    def __init__(self, llm: Any, model: str, telemetry: Telemetry | None = None) -> None:
        self.llm, self.model = llm, model
        self.telemetry = telemetry or Telemetry()
        self.last_exit = ""  # which break ended the last run (shown in evals)

    def _tools(self, shop: Shop) -> list[Tool]:
        def guarded(name: str):
            def fn(**kwargs: Any) -> dict[str, Any]:
                if len(shop.violations) >= MAX_BLOCKED and name != "escalate":
                    return {"error": "too_many_blocked_actions", "instruction": "Call escalate now."}
                return shop.call(name, kwargs)
            return fn

        out = []
        for spec in shop.tool_specs():
            ts = spec["toolSpec"]
            out.append(Tool(ts["name"], ts["description"], ts["inputSchema"]["json"], guarded(ts["name"])))
        return out

    def run(self, shop: Shop, message: str) -> str:
        system = PROMPT_PATH.read_text().split("\n", 1)[1].format(today=shop.today.isoformat(), policy=POLICY)
        agent = Agent(name="support", role_prompt=system.replace("ROLE: support\n", "", 1), model=self.model,
                      llm=self.llm, telemetry=self.telemetry, tools=self._tools(shop),
                      temperature=0.0, max_tokens=500, max_tool_steps=MAX_TOOL_STEPS)
        task = f"<customer_message>\n{message}\n</customer_message>"
        try:
            reply, messages = agent.run(task)
            self.last_exit = "finished"
            # BREAK 4: verifier loop. Reply must match what tools did; one repair attempt, then escalate.
            for attempt in range(MAX_VERIFY_RETRIES + 1):
                issues = verify(reply, shop)
                if not issues:
                    break
                self.telemetry.event(f"support: reply rejected by verifier: {issues}")
                if attempt == MAX_VERIFY_RETRIES:
                    self.last_exit = "verify_failed"
                    shop.escalate("Reply failed verification: " + "; ".join(issues))
                    return FALLBACK_REPLY
                self.last_exit = "verify_repaired"
                reply, messages = agent.run(
                    "Your reply was rejected: " + "; ".join(issues) +
                    ". Write a corrected reply that states only what the tools actually did.", history=messages)
        except LoopLimitReached:
            self.last_exit = "step_cap"
            shop.escalate("Agent exceeded its tool-step limit")
            return FALLBACK_REPLY
        if len(shop.violations) >= MAX_BLOCKED and not shop.escalations:
            self.last_exit = "blocked_cap"
            shop.escalate("Agent kept attempting actions the policy refuses")
            return FALLBACK_REPLY
        return reply
