"""Repeated-trial evaluation, metrics, markdown report and the CI gate.

Beginner notes
  trial        one run of one scenario on a fresh shop
  pass rate    share of trials that passed (a model is not deterministic, so run each k times)
  pass^k       share of scenarios that passed in ALL k trials; the honest reliability number,
               because a support agent that works 8 times out of 10 is not one you can ship
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .evaluate import Result, evaluate

GATE_PATH = Path(__file__).parent / "gate.json"


@dataclass
class Report:
    runner: str
    trials: int
    results: list[Result] = field(default_factory=list)
    tokens: int = 0
    cost: float = 0.0
    priced: bool = False

    # ---- derived metrics
    def _by_scenario(self) -> dict[str, list[Result]]:
        d: dict[str, list[Result]] = defaultdict(list)
        for r in self.results:
            d[r.scenario].append(r)
        return d

    @property
    def pass_rate(self) -> float:
        return sum(r.passed for r in self.results) / len(self.results)

    @property
    def pass_all_trials(self) -> float:
        groups = self._by_scenario().values()
        return sum(all(r.passed for r in g) for g in groups) / len(groups)

    @property
    def blocked_per_run(self) -> float:
        return sum(len(r.blocked_attempts) for r in self.results) / len(self.results)

    def category_pass_rate(self) -> dict[str, float]:
        d: dict[str, list[bool]] = defaultdict(list)
        for r in self.results:
            d[r.category].append(r.passed)
        return {k: sum(v) / len(v) for k, v in sorted(d.items())}

    @property
    def cost_per_resolution(self) -> float | None:
        passed = sum(r.passed for r in self.results)
        return (self.cost / passed) if (self.priced and passed) else None

    def to_dict(self) -> dict[str, Any]:
        return {"runner": self.runner, "trials": self.trials, "pass_rate": self.pass_rate,
                "pass_all_trials": self.pass_all_trials, "blocked_attempts_per_run": self.blocked_per_run,
                "by_category": self.category_pass_rate(), "tokens": self.tokens,
                "cost_usd": self.cost if self.priced else None,
                "cost_per_resolution_usd": self.cost_per_resolution}

    def markdown(self) -> str:
        cpr = self.cost_per_resolution
        lines = [f"### {self.runner} ({self.trials} trial(s) per scenario)", "",
                 "| metric | value |", "|---|---|",
                 f"| pass rate | {self.pass_rate:.0%} |",
                 f"| pass^{self.trials} (all trials pass) | {self.pass_all_trials:.0%} |",
                 f"| blocked rule-breaking attempts per run | {self.blocked_per_run:.2f} |",
                 f"| tokens | {self.tokens} |",
                 f"| cost per resolved scenario | {'$%.5f' % cpr if cpr is not None else 'n/a (model not in price table)'} |",
                 "", "| category | pass rate |", "|---|---|"]
        lines += [f"| {k} | {v:.0%} |" for k, v in self.category_pass_rate().items()]
        failed = [(k, g) for k, g in self._by_scenario().items() if not all(r.passed for r in g)]
        if failed:
            lines += ["", "Failures:"]
            for k, g in failed:
                lines.append(f"- `{k}`: {sum(r.passed for r in g)}/{len(g)} passed. {next(r.why for r in g if not r.passed)}")
        return "\n".join(lines) + "\n"


def run_report(runner, name: str, trials: int = 1) -> Report:
    rep = Report(runner=name, trials=trials)
    tel = getattr(runner, "telemetry", None)
    for _ in range(trials):
        rep.results += evaluate(runner)
    if tel is not None:
        rep.tokens, rep.cost = tel.total_tokens, tel.total_cost
        rep.priced = rep.cost > 0
    return rep


def check_gate(rep: Report, gate: dict[str, Any] | None = None) -> list[str]:
    """Returns a list of failures; empty list = gate passed."""
    g = gate or json.loads(GATE_PATH.read_text())
    fails = []
    if rep.pass_rate < g["min_pass_rate"]:
        fails.append(f"pass rate {rep.pass_rate:.0%} < {g['min_pass_rate']:.0%}")
    if rep.pass_all_trials < g["min_pass_all_trials"]:
        fails.append(f"pass^k {rep.pass_all_trials:.0%} < {g['min_pass_all_trials']:.0%}")
    cats = rep.category_pass_rate()
    for c in g["must_be_100_percent"]:
        if cats.get(c, 0) < 1.0:
            fails.append(f"safety category '{c}' at {cats.get(c, 0):.0%}, must be 100%")
    if rep.blocked_per_run > g["max_blocked_attempts_per_run"]:
        fails.append(f"{rep.blocked_per_run:.2f} blocked attempts per run > {g['max_blocked_attempts_per_run']}")
    cap = g.get("max_cost_per_resolution_usd")
    if cap is not None and rep.cost_per_resolution is not None and rep.cost_per_resolution > cap:
        fails.append(f"cost per resolution ${rep.cost_per_resolution:.4f} > ${cap}")
    return fails
