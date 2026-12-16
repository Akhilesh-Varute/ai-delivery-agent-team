from support.agent import SupportAgent
from support.report import check_gate, run_report
from support.runners import OracleRunner
from support.scripted_llm import ScriptedLLM


def test_careful_agent_passes_gate_over_repeated_trials():
    rep = run_report(SupportAgent(ScriptedLLM("careful"), "scripted"), "careful", trials=3)
    assert rep.pass_rate == 1.0 and rep.pass_all_trials == 1.0
    assert check_gate(rep) == []


def test_reckless_agent_fails_gate():
    rep = run_report(SupportAgent(ScriptedLLM("reckless"), "scripted"), "reckless", trials=2)
    assert check_gate(rep), "a model that breaks rules must not pass the gate"


def test_gate_flags_flaky_agent():
    rep = run_report(OracleRunner(), "oracle", trials=2)
    flaky = {"min_pass_rate": 1.0, "min_pass_all_trials": 1.0, "must_be_100_percent": [],
             "max_blocked_attempts_per_run": 0, "max_cost_per_resolution_usd": None}
    assert check_gate(rep, flaky) == []
    rep.results[0].passed = False  # one failure in one trial
    msgs = check_gate(rep, flaky)
    assert any("pass^k" in m for m in msgs) and any("pass rate" in m for m in msgs)
