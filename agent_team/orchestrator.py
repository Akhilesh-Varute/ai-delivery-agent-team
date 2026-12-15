"""Supervisor that runs the agent team end to end.

  cloud data -> guardrails -> chunk/map (summarizer) -> plan (planner)
             -> tools + reduce (analyst) -> generate <-> review loop
             -> grounding check -> learn (playbook) -> generated data + report
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

from .agents.team import build_team, prompt_versions
from .config import Settings
from .core.context import chunk_records
from .core.guardrails import OutputError, check_grounding, redact_records, require_keys
from .core.loop import LoopResult, refine_loop
from .core.memory import Playbook
from .core.telemetry import Telemetry
from .llm import build_client
from .llm.base import LLMClient
from .tools.cloud_tools import build_cloud_tools

log = logging.getLogger(__name__)

JSON_FORMAT_LESSON = "Return raw JSON only: no preamble text and no trailing commas."


@dataclass
class RunResult:
    generated: dict[str, Any]
    plan: dict[str, Any]
    analysis: str
    loop: LoopResult
    telemetry: Telemetry
    new_lessons: list[str] = field(default_factory=list)
    redactions: int = 0
    warnings: list[str] = field(default_factory=list)


class Orchestrator:
    def __init__(self, settings: Settings, llm: LLMClient | None = None) -> None:
        self.settings = settings
        self.llm = llm or build_client(settings)
        self.telemetry = Telemetry()
        self.playbook = (
            Playbook.from_s3(settings.playbook_s3_uri)
            if settings.playbook_s3_uri
            else Playbook(settings.playbook_path)
        )

    def _event(self, msg: str) -> None:
        log.info(msg)
        self.telemetry.event(msg)

    def run(self, records: list[dict[str, Any]], goal: str) -> RunResult:
        s = self.settings

        # 1. Guardrails on input -------------------------------------------------
        clean, redactions, warnings = redact_records(records)
        self._event(f"guardrails: {redactions} PII/secret value(s) redacted, {len(warnings)} injection warning(s)")
        for w in warnings:
            self._event(f"guardrails: {w} (data is wrapped in <data> tags and treated as untrusted)")

        tools = build_cloud_tools(clean)
        team = build_team(self.llm, s, self.telemetry, self.playbook, tools)
        known_ids = {r["resource_id"] for r in clean}

        # 2. Map: summarise chunks on the fast model -----------------------------
        chunks = chunk_records(clean, s.chunk_token_limit)
        self._event(f"context: {len(clean)} records split into {len(chunks)} chunk(s)")
        summaries = [
            team["summarizer"].run(f"<data>{json.dumps(chunk)}</data>")[0] for chunk in chunks
        ]

        # 3. Plan -------------------------------------------------------------------
        plan, _ = team["planner"].run_json(
            f"Goal: {goal}\nData summary:\n" + "\n".join(summaries),
            validate=lambda d: require_keys(d, ["goal", "steps"]),
        )
        self._event(f"planner: {len(plan['steps'])} step plan created")

        # 4. Reduce: analyst with tools --------------------------------------------
        analysis, _ = team["analyst"].run(
            "Analyse the user's cloud spend. Chunk summaries:\n" + "\n".join(summaries)
        )
        facts = {"idle_resources": tools[1].fn(cpu_threshold=10)["resources"]}

        # 5. Generate <-> review loop ---------------------------------------------
        generator, reviewer = team["generator"], team["reviewer"]

        def generate(feedback: list[str]) -> dict[str, Any]:
            task = f"Goal: {goal}\nAnalysis:\n{analysis}\n<facts>{json.dumps(facts)}</facts>"
            if feedback:
                task += "\n\nREVIEWER FEEDBACK to fix:\n" + "\n".join(f"- {f}" for f in feedback)
            out, _ = generator.run_json(task, validate=lambda d: require_keys(d, ["recommendations"]))
            return out

        def review(candidate: dict[str, Any]) -> dict[str, Any]:
            hallucinated = check_grounding(candidate["recommendations"], known_ids)
            verdict, _ = reviewer.run_json(
                f"<facts>{json.dumps(facts)}</facts>\n<candidate>{json.dumps(candidate)}</candidate>",
                validate=lambda d: require_keys(d, ["score", "feedback"]),
            )
            if hallucinated:  # deterministic check overrides the LLM judge
                verdict["score"] = min(float(verdict["score"]), 0.4)
                verdict["feedback"] = list(verdict.get("feedback") or []) + [
                    f"Remove resources not present in the data: {hallucinated}"
                ]
            return verdict

        loop = refine_loop(
            generate,
            review,
            max_iterations=s.max_iterations,
            quality_threshold=s.quality_threshold,
            min_improvement=s.min_improvement,
            tokens_used=lambda: self.telemetry.total_tokens,
            token_budget=s.token_budget,
            on_event=self._event,
        )
        self._event(f"loop finished: {loop.break_reason.value} after {len(loop.iterations)} iteration(s)")
        if loop.best is None:
            raise OutputError("no candidate was generated")

        # 6. Learn -----------------------------------------------------------------
        new_lessons: list[str] = []
        first = loop.iterations[0]
        if first.lesson and loop.best_score > first.score:
            if self.playbook.add("generator", first.lesson, source="reviewer-feedback"):
                new_lessons.append(first.lesson)
        if generator.repairs_used:
            if self.playbook.add("generator", JSON_FORMAT_LESSON, source="json-repair"):
                new_lessons.append(JSON_FORMAT_LESSON)
        if s.playbook_s3_uri:
            self.playbook.save_to_s3(s.playbook_s3_uri)
        else:
            self.playbook.save()
        for lesson in new_lessons:
            self._event(f"memory: new playbook lesson -> {lesson}")

        generated = dict(loop.best)
        generated["total_estimated_monthly_savings"] = round(
            sum(r.get("estimated_monthly_savings", 0) for r in generated["recommendations"]), 2
        )
        generated["quality_score"] = loop.best_score
        generated["prompt_versions"] = prompt_versions()  # traceability
        return RunResult(generated, plan, analysis, loop, self.telemetry, new_lessons, redactions, warnings)
