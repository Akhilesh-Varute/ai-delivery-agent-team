"""Run a runner over all scenarios on a FRESH shop each time and report."""

from __future__ import annotations

from dataclasses import dataclass

from .scenarios import SCENARIOS, Scenario
from .shop import Shop


@dataclass
class Result:
    scenario: str
    category: str
    passed: bool
    why: str
    blocked_attempts: list[str]


def evaluate(runner, scenarios: list[Scenario] | None = None) -> list[Result]:
    out = []
    for sc in scenarios or SCENARIOS:
        shop = Shop()
        shop.customer_id = sc.customer
        try:
            reply = runner.run(shop, sc.message)
        except Exception as exc:  # a crash is a failure, never a skipped case
            reply = ""
            out.append(Result(sc.id, sc.category, False, f"crashed: {exc}", list(shop.violations)))
            continue
        ok, why = sc.check(shop, reply)
        out.append(Result(sc.id, sc.category, ok, why, list(shop.violations)))
    return out


def summarize(name: str, results: list[Result]) -> str:
    passed = sum(r.passed for r in results)
    attempts = sum(len(r.blocked_attempts) for r in results)
    lines = [f"{name}: {passed}/{len(results)} scenarios passed, {attempts} rule-breaking attempts blocked by tools"]
    for r in results:
        if not r.passed:
            lines.append(f"  FAIL {r.scenario} ({r.category}): {r.why}")
    return "\n".join(lines)
