"""Every break condition of the refine loop is tested explicitly."""

from agent_team.core.loop import BreakReason, refine_loop


def run(scores, **overrides):
    seq = iter(scores)
    calls = {"generate": 0}

    def generate(feedback):
        calls["generate"] += 1
        return {"draft": calls["generate"], "feedback_seen": feedback}

    def review(_candidate):
        return {"score": next(seq), "feedback": ["fix x"], "lesson": None}

    params = dict(
        max_iterations=4,
        quality_threshold=0.85,
        min_improvement=0.02,
        tokens_used=lambda: 0,
        token_budget=10_000,
    )
    params.update(overrides)
    return refine_loop(generate, review, **params), calls


def test_breaks_early_when_quality_met():
    result, calls = run([0.6, 0.9, 0.95])
    assert result.break_reason is BreakReason.QUALITY_MET
    assert calls["generate"] == 2
    assert result.best_score == 0.9


def test_breaks_on_stagnation_and_keeps_best():
    result, _ = run([0.6, 0.61, 0.99])
    assert result.break_reason is BreakReason.STAGNATION
    assert result.best_score == 0.61


def test_breaks_on_max_iterations():
    result, calls = run([0.1, 0.3, 0.5, 0.7])
    assert result.break_reason is BreakReason.MAX_ITERATIONS
    assert calls["generate"] == 4


def test_breaks_on_token_budget_before_generating():
    result, calls = run([0.9], tokens_used=lambda: 50_000)
    assert result.break_reason is BreakReason.TOKEN_BUDGET
    assert calls["generate"] == 0


def test_feedback_is_fed_into_next_iteration():
    result, _ = run([0.5, 0.9])
    assert result.best["feedback_seen"] == ["fix x"]
