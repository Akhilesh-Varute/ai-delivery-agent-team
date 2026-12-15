"""A single specialised agent: role prompt + model + tools + playbook memory.

Two loops live here:

1. Tool-use loop (ReAct style): the model reasons, asks for a tool, gets the
   result, and continues until it stops asking for tools.
     break  -> stop_reason == end_turn
     break  -> max_tool_steps reached (guards against infinite tool ping-pong)

2. JSON repair loop: if structured output fails validation, the exact parser
   error goes back to the model to self-correct.
     break  -> output validates
     break  -> max_json_repairs reached (fail loudly, never loop forever)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from ..llm.base import LLMClient, LLMResponse
from .guardrails import OutputError, extract_json
from .memory import Playbook
from .telemetry import Telemetry


class LoopLimitReached(RuntimeError):
    pass


@dataclass
class Tool:
    name: str
    description: str
    schema: dict[str, Any]
    fn: Callable[..., Any]

    def spec(self) -> dict[str, Any]:
        return {"toolSpec": {"name": self.name, "description": self.description, "inputSchema": {"json": self.schema}}}


@dataclass
class Agent:
    name: str
    role_prompt: str
    model: str
    llm: LLMClient
    telemetry: Telemetry
    playbook: Playbook | None = None
    tools: list[Tool] = field(default_factory=list)
    temperature: float = 0.2
    max_tokens: int = 2048
    max_tool_steps: int = 6
    max_json_repairs: int = 2
    repairs_used: int = 0

    @property
    def system_prompt(self) -> str:
        learned = self.playbook.render(self.name) if self.playbook else ""
        return f"ROLE: {self.name}\n{self.role_prompt}{learned}"

    def _call(self, messages: list[dict[str, Any]]) -> LLMResponse:
        resp = self.llm.converse(
            model=self.model,
            system=self.system_prompt,
            messages=messages,
            tools=[t.spec() for t in self.tools] or None,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
        )
        self.telemetry.record(self.name, resp)
        return resp

    # ------------------------------------------------------------ tool loop
    def run(self, task: str, history: list[dict[str, Any]] | None = None) -> tuple[str, list[dict[str, Any]]]:
        messages = list(history or []) + [{"role": "user", "content": [{"text": task}]}]
        tools_by_name = {t.name: t for t in self.tools}

        for step in range(1, self.max_tool_steps + 1):
            resp = self._call(messages)
            messages.append({"role": "assistant", "content": resp.raw_content or [{"text": resp.text}]})

            if resp.stop_reason != "tool_use" or not resp.tool_calls:
                return resp.text, messages                    # break: model is done

            results = []
            for call in resp.tool_calls:
                tool = tools_by_name.get(call.name)
                try:
                    if tool is None:
                        raise KeyError(f"unknown tool {call.name}")
                    output = tool.fn(**call.input)
                    results.append({"toolResult": {"toolUseId": call.id, "content": [{"json": output}]}})
                    self.telemetry.event(f"{self.name}: tool {call.name}({json.dumps(call.input)}) ok")
                except Exception as exc:  # tool errors go back to the model, not up the stack
                    results.append(
                        {"toolResult": {"toolUseId": call.id, "status": "error", "content": [{"text": str(exc)}]}}
                    )
                    self.telemetry.event(f"{self.name}: tool {call.name} failed: {exc}")
            messages.append({"role": "user", "content": results})

        raise LoopLimitReached(f"{self.name}: exceeded {self.max_tool_steps} tool steps")  # break: safety cap

    # ----------------------------------------------------------- json loop
    def run_json(
        self, task: str, validate: Callable[[Any], None] | None = None
    ) -> tuple[Any, list[dict[str, Any]]]:
        text, messages = self.run(task)
        for attempt in range(self.max_json_repairs + 1):
            try:
                data = extract_json(text)
                if validate:
                    validate(data)
                return data, messages                          # break: valid output
            except OutputError as err:
                if attempt == self.max_json_repairs:
                    raise                                      # break: repair budget spent
                self.repairs_used += 1
                self.telemetry.event(f"{self.name}: output rejected ({err}); asking model to repair")
                text, messages = self.run(
                    f"Your previous response was not valid JSON for this task: {err}. "
                    "Return ONLY the corrected JSON, with no prose before or after it.",
                    history=messages,
                )
        raise AssertionError("unreachable")
