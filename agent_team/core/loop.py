"""The generate -> critique -> refine loop with explicit break conditions.

This is the heart of the delivery story. Early versions looped "until the
reviewer was happy", which occasionally never happened and burned tokens.
Every exit is now named, measured and reported:

  QUALITY_MET     score >= quality_threshold         (success, stop early)
  STAGNATION      score improved < min_improvement   (more loops won't help)
  TOKEN_BUDGET    run already spent its token budget  (cost guard)
  MAX_ITERATIONS  hard cap reached                    (last-resort guard)

The best-scoring candidate is always kept, so a break never loses good work.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable


class BreakReason(str, Enum):
    QUALITY_MET = "QUALITY_MET"
    STAGNATION = "STAGNATION"
    TOKEN_BUDGET = "TOKEN_BUDGET"
    MAX_ITERATIONS = "MAX_ITERATIONS"


@dataclass
class Iteration:
    number: int
    score: float
    feedback: list[str]
    lesson: str | None


@dataclass
class LoopResult:
    best: Any
    best_score: float
    break_reason: BreakReason
    iterations: list[Iteration] = field(default_factory=list)


def refine_loop(
    generate: Callable[[list[str]], Any],
    review: Callable[[Any], dict[str, Any]],
    *,
    max_iterations: int,
    quality_threshold: float,
    min_improvement: float,
    tokens_used: Callable[[], int],
    token_budget: int,
    on_event: Callable[[str], None] = lambda _m: None,
) -> LoopResult:
    feedback: list[str] = []
    best, best_score, prev_score = None, -1.0, None
    iterations: list[Iteration] = []
    reason = BreakReason.MAX_ITERATIONS

    for n in range(1, max_iterations + 1):
        if tokens_used() >= token_budget:
            reason = BreakReason.TOKEN_BUDGET
            on_event(f"iteration {n}: token budget {token_budget} exhausted -> break")
            break

        candidate = generate(feedback)
        verdict = review(candidate)
        score = float(verdict.get("score", 0))
        feedback = list(verdict.get("feedback") or [])
        iterations.append(Iteration(n, score, feedback, verdict.get("lesson")))
        on_event(f"iteration {n}: reviewer score {score:.2f}")

        if score > best_score:
            best, best_score = candidate, score

        if score >= quality_threshold:
            reason = BreakReason.QUALITY_MET
            on_event(f"iteration {n}: score >= {quality_threshold} -> break (quality met)")
            break
        if prev_score is not None and score - prev_score < min_improvement:
            reason = BreakReason.STAGNATION
            on_event(f"iteration {n}: improvement {score - prev_score:+.3f} < {min_improvement} -> break (stagnation)")
            break
        prev_score = score
        on_event(f"iteration {n}: below threshold, feeding {len(feedback)} critique point(s) back -> continue")
    else:
        on_event(f"max iterations ({max_iterations}) reached -> break")

    return LoopResult(best, best_score, reason, iterations)
