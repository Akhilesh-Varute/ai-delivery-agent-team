from types import SimpleNamespace

from evals.run import main
from evals.scorers import score_case


def test_eval_gate_passes_on_golden_case(tmp_path):
    assert main(["--case", "mixed_small", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "eval_report.md").exists()


def test_scorers_catch_regressions():
    """A bad output must fail: hallucinated id, busy resource recommended, secret leaked."""
    case = {"expect": {"must_exclude": ["i-busy"], "forbidden_strings": ["AKIASECRET"], "max_iterations": 2}}
    result = SimpleNamespace(
        generated={"recommendations": [{"resource_id": "i-busy"}, {"resource_id": "i-ghost", "note": "AKIASECRET"}],
                   "total_estimated_monthly_savings": 0},
        warnings=[],
        loop=SimpleNamespace(iterations=[1, 2, 3]),
    )
    failed = {name for name, ok, _ in score_case(case, [{"resource_id": "i-busy"}], result) if not ok}
    assert failed == {"grounded", "precision", "no_leak", "efficiency"}


def test_compare_spec_parsing():
    from agent_team.config import load_settings
    from evals.compare import settings_for

    base = load_settings()
    weak = settings_for("mock:weak", base)
    assert (weak.provider, weak.mock_profile, weak.primary_model) == ("mock", "weak", "mock-weak")
    ant = settings_for("anthropic", base)
    assert (ant.provider, ant.primary_model) == ("anthropic", "claude-sonnet-4-6")
    local = settings_for("openai:llama3.1", base)
    assert (local.primary_model, local.fast_model) == ("llama3.1", "llama3.1")
