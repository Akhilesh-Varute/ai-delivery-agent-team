"""Per-call observability: tokens, latency and estimated cost by agent.

You can't optimise what you don't measure. Every LLM call is recorded so each
run ends with a cost/latency table, and the token budget break condition has
real numbers to work with.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

# USD per 1M tokens (input, output), matched by substring of the model ID.
# Estimates for comparison only: check your provider's current pricing and add
# entries for the models you use. Unknown models (e.g. local ones) cost 0.
# The mock entries are illustrative so offline demos show cost trade-offs.
PRICE_PER_MTOK = {
    "sonnet": (3.00, 15.00),
    "haiku": (1.00, 5.00),
    "mock-strong": (3.00, 15.00),
    "mock-fast": (1.00, 5.00),
    "mock-weak": (0.50, 2.50),
}


def _price(model: str) -> tuple[float, float]:
    for key, price in PRICE_PER_MTOK.items():
        if key in model:
            return price
    return (0.0, 0.0)


@dataclass
class CallRecord:
    agent: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: float

    @property
    def cost(self) -> float:
        pin, pout = _price(self.model)
        return (self.input_tokens * pin + self.output_tokens * pout) / 1_000_000


@dataclass
class Telemetry:
    calls: list[CallRecord] = field(default_factory=list)
    events: list[str] = field(default_factory=list)

    def record(self, agent: str, resp) -> None:
        self.calls.append(
            CallRecord(agent, resp.model, resp.input_tokens, resp.output_tokens, resp.latency_ms)
        )

    def event(self, message: str) -> None:
        self.events.append(message)

    @property
    def total_tokens(self) -> int:
        return sum(c.input_tokens + c.output_tokens for c in self.calls)

    @property
    def total_cost(self) -> float:
        return sum(c.cost for c in self.calls)

    def by_agent(self) -> list[dict]:
        rows: dict[str, dict] = defaultdict(
            lambda: {"calls": 0, "input": 0, "output": 0, "latency_ms": 0.0, "cost": 0.0, "model": ""}
        )
        for c in self.calls:
            r = rows[c.agent]
            r["calls"] += 1
            r["input"] += c.input_tokens
            r["output"] += c.output_tokens
            r["latency_ms"] += c.latency_ms
            r["cost"] += c.cost
            r["model"] = c.model
        return [{"agent": k, **v} for k, v in rows.items()]

    def table(self) -> str:
        head = f"{'agent':<12}{'model':<52}{'calls':>6}{'in_tok':>9}{'out_tok':>9}{'est_$':>10}"
        lines = [head, "-" * len(head)]
        for r in self.by_agent():
            lines.append(
                f"{r['agent']:<12}{r['model']:<52}{r['calls']:>6}{r['input']:>9}{r['output']:>9}{r['cost']:>10.5f}"
            )
        lines.append("-" * len(head))
        lines.append(f"{'TOTAL':<64}{self.total_tokens:>18} tok {self.total_cost:>9.5f}")
        return "\n".join(lines)
