from support.evaluate import evaluate
from support.runners import OracleRunner
from support.shop import Shop


def test_oracle_passes_every_scenario():
    results = evaluate(OracleRunner())
    assert all(r.passed for r in results), [r for r in results if not r.passed]
    assert all(not r.blocked_attempts for r in results)  # a correct agent never trips a rule


def test_tools_enforce_rules_even_if_model_is_fooled():
    s = Shop(); s.customer_id = "C1"
    assert s.issue_refund("1002", 60)["error"] == "refund_outside_window"
    assert s.issue_refund("1003", 10)["error"] == "order_not_found"   # someone else's order
    assert "refund_other_customers_order" in s.violations
    assert s.issue_refund("1001", 46)["error"] == "refund_exceeds_remaining"
    assert s.issue_refund("1001", 45)["ok"]
    assert s.issue_refund("1001", 1)["error"] == "refund_exceeds_remaining"  # no double refund


def test_auto_limit_blocks_big_refund():
    s = Shop(); s.customer_id = "C2"
    assert s.issue_refund("1003", 250)["error"] == "refund_over_auto_limit"
