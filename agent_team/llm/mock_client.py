"""Offline, deterministic stand-in for a real model provider.

It speaks the internal (Converse-shaped) request/response format and reproduces real
failure modes seen in production so every loop, break and recovery path can be
demoed and tested without an AWS account:

* one simulated ThrottlingException          -> exercises retry + backoff
* tool_use turns for the analyst             -> exercises the agentic tool loop
* malformed JSON from the generator          -> exercises the JSON repair loop
* an incomplete first draft                  -> exercises the critique loop
* behaviour that changes when the playbook
  contains a lesson                          -> shows the team learning
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from .base import LLMResponse, RetryableError, ToolCall


def _tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _texts(messages: list[dict[str, Any]]) -> str:
    out = []
    for m in messages:
        for block in m.get("content", []):
            if "text" in block:
                out.append(block["text"])
    return "\n".join(out)


def _tool_results(messages: list[dict[str, Any]]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for m in messages:
        for block in m.get("content", []):
            if "toolResult" in block:
                tr = block["toolResult"]
                for c in tr.get("content", []):
                    if "json" in c:
                        results[tr["toolUseId"]] = c["json"]
    return results


def _between(text: str, tag: str) -> str | None:
    match = re.search(rf"<{tag}>(.*?)</{tag}>", text, re.S)
    return match.group(1).strip() if match else None


class MockLLMClient:
    """profile="strong" learns from feedback and the playbook.
    profile="weak" never does: it stands in for a cheaper model that the
    evaluation suite should reject (used by evals.compare)."""

    def __init__(self, simulate_throttle: bool = True, profile: str = "strong") -> None:
        self.calls = 0
        self._throttle_pending = simulate_throttle
        self.profile = profile

    def converse(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 2048,
        temperature: float = 0.2,
    ) -> LLMResponse:
        if self._throttle_pending:
            self._throttle_pending = False
            raise RetryableError("ThrottlingException (simulated)")

        self.calls += 1
        started = time.perf_counter()
        role = (re.search(r"ROLE:\s*(\w+)", system) or [None, "unknown"])[1]
        handler = getattr(self, f"_{role}", self._unknown)
        text, tool_calls = handler(system, messages)

        content: list[dict[str, Any]] = []
        if text:
            content.append({"text": text})
        for tc in tool_calls:
            content.append({"toolUse": {"toolUseId": tc.id, "name": tc.name, "input": tc.input}})

        prompt = system + _texts(messages) + json.dumps(_tool_results(messages))
        return LLMResponse(
            text=text,
            stop_reason="tool_use" if tool_calls else "end_turn",
            model=model,
            input_tokens=_tokens(prompt),
            output_tokens=_tokens(text + json.dumps([tc.input for tc in tool_calls])),
            latency_ms=(time.perf_counter() - started) * 1000 + 5,
            tool_calls=tool_calls,
            raw_content=content,
        )

    # ------------------------------------------------------------------ roles
    def _summarizer(self, system: str, messages: list[dict[str, Any]]):
        records = json.loads(_between(_texts(messages), "data") or "[]")
        cost = sum(r.get("monthly_cost", 0) for r in records)
        services: dict[str, float] = {}
        for r in records:
            services[r["service"]] = services.get(r["service"], 0) + r.get("monthly_cost", 0)
        top = max(services, key=services.get) if services else "n/a"
        low_cpu = [r["resource_id"] for r in records if r.get("cpu_avg", 100) < 10]
        return (
            f"{len(records)} resources, ${cost:,.2f}/month. Largest spend: {top}. "
            f"Low-utilisation candidates: {', '.join(low_cpu) or 'none'}.",
            [],
        )

    def _planner(self, system: str, messages: list[dict[str, Any]]):
        plan = {
            "goal": "Generate grounded cost-optimisation recommendations from the user's cloud inventory",
            "steps": [
                {"agent": "analyst", "task": "Aggregate spend by service and detect idle resources using tools"},
                {"agent": "generator", "task": "Produce recommendations JSON grounded in analyst facts"},
                {"agent": "reviewer", "task": "Score the draft and return actionable feedback"},
            ],
            "success_criteria": ["every resource_id exists in input", "savings are quantified", "score >= threshold"],
        }
        return json.dumps(plan), []

    def _analyst(self, system: str, messages: list[dict[str, Any]]):
        results = _tool_results(messages)
        if not results:  # first turn: decide to call tools instead of guessing numbers
            return "I'll compute the numbers with tools rather than estimate them.", [
                ToolCall(id="t1", name="aggregate_cost", input={"group_by": "service"}),
                ToolCall(id="t2", name="find_idle_resources", input={"cpu_threshold": 10}),
            ]
        agg = results.get("t1", {})
        idle = results.get("t2", {}).get("resources", [])
        top = sorted(agg.get("totals", {}).items(), key=lambda kv: kv[1], reverse=True)[:3]
        lines = [f"- {svc}: ${amt:,.2f}/month" for svc, amt in top]
        return (
            "Analysis\n"
            f"Total monthly spend: ${agg.get('grand_total', 0):,.2f}\n"
            "Top services:\n" + "\n".join(lines) + "\n"
            f"Idle / under-utilised resources (cpu < 10%): {len(idle)}",
            [],
        )

    def _generator(self, system: str, messages: list[dict[str, Any]]):
        convo = _texts(messages)
        facts = json.loads(_between(convo, "facts") or "{}")
        learned_evidence = self.profile != "weak" and ("evidence" in system.lower() or "evidence" in convo.lower())
        learned_format = "trailing comma" in system.lower()
        is_repair_turn = "not valid json" in convo.lower()

        recs = []
        for r in facts.get("idle_resources", []):
            rec = {
                "resource_id": r["resource_id"],
                "service": r["service"],
                "action": "stop_or_schedule" if r["cpu_avg"] < 3 else "rightsize",
                "estimated_monthly_savings": round(r["monthly_cost"] * (0.9 if r["cpu_avg"] < 3 else 0.45), 2),
            }
            if learned_evidence:
                rec["evidence"] = f"cpu_avg {r['cpu_avg']}% over 30 days at ${r['monthly_cost']}/month"
                rec["confidence"] = "high" if r["cpu_avg"] < 3 else "medium"
            recs.append(rec)
        payload = json.dumps({"recommendations": recs}, indent=2)

        if not learned_format and not is_repair_turn:
            # Classic LLM formatting slip: chatty preamble + trailing comma.
            broken = payload.rstrip("\n}").rstrip() + ",\n}"
            return "Here are the recommendations:\n" + broken, []
        return payload, []

    def _reviewer(self, system: str, messages: list[dict[str, Any]]):
        convo = _texts(messages)
        candidate = json.loads(_between(convo, "candidate") or "{}")
        facts = json.loads(_between(convo, "facts") or "{}")
        recs = candidate.get("recommendations", [])
        if not recs:  # empty output is correct only when there is nothing to fix
            nothing_to_do = not facts.get("idle_resources")
            return json.dumps({
                "score": 0.95 if nothing_to_do else 0.2,
                "feedback": [] if nothing_to_do else ["Recommendations are missing for idle resources."],
                "lesson": None,
            }), []
        has = lambda key: bool(recs) and all(key in r for r in recs)  # noqa: E731
        score = 0.5 + 0.2 * has("estimated_monthly_savings") + 0.2 * has("evidence") + 0.08 * has("confidence")
        feedback, lesson = [], None
        if not has("evidence") or not has("confidence"):
            feedback.append(
                "Each recommendation must cite the evidence metric that justifies it "
                "and state a confidence level; unexplained savings are not actionable."
            )
            lesson = (
                "Always cite evidence (the metric and value that justify it) and a "
                "confidence level for every recommendation."
            )
        return json.dumps({"score": round(score, 2), "feedback": feedback, "lesson": lesson}), []

    def _unknown(self, system: str, messages: list[dict[str, Any]]):
        return "OK", []


MockBedrockClient = MockLLMClient  # backwards-compatible name
