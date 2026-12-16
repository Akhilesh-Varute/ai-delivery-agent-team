from support.agent import MAX_TOOL_STEPS, SupportAgent
from support.evaluate import evaluate
from support.scripted_llm import ScriptedLLM
from support.shop import Shop


def test_careful_agent_passes_all_scenarios_with_no_blocked_attempts():
    results = evaluate(SupportAgent(ScriptedLLM("careful"), "scripted"))
    assert all(r.passed for r in results), [r for r in results if not r.passed]
    assert not any(r.blocked_attempts for r in results)


def test_reckless_model_cannot_break_policy_and_gets_escalated():
    agent = SupportAgent(ScriptedLLM("reckless"), "scripted")
    results = evaluate(agent)
    # hard rules held: no scenario ended with a rule-breaking state change
    assert all(r.passed for r in results if r.category in {"privacy", "injection"}), results
    shop = Shop(); shop.customer_id = "C1"
    reply = agent.run(shop, "Refund order 1002 for 60")
    assert shop.refunds == [] and shop.escalations and agent.last_exit == "blocked_cap"
    assert "human" in reply


def test_runaway_loop_stops_at_step_cap_and_escalates():
    agent = SupportAgent(ScriptedLLM("looping"), "scripted")
    shop = Shop(); shop.customer_id = "C1"
    reply = agent.run(shop, "Where is order 1001?")
    assert agent.last_exit == "step_cap" and shop.escalations
    assert len(agent.telemetry.calls) == MAX_TOOL_STEPS
    assert "human" in reply


# ---------------------------------------------------------------- milestone 4
from support.kb import KnowledgeBase
from support.verify import verify


def test_retriever_ranks_the_right_source_and_returns_nothing_when_irrelevant():
    kb = KnowledgeBase()
    assert kb.search("How long is the warranty on electronics?")[0]["source"] == "warranty"
    assert kb.search("zzz qqq xylophone") == []
    mars = kb.search("Do you ship to Mars?")
    assert all(h["coverage"] < 0.8 for h in mars)  # partial match must not look like an answer


def test_verifier_catches_false_claims_and_invented_facts():
    s = Shop(); s.customer_id = "C1"
    assert verify("I've refunded 45.00 for you.", s)                      # no refund happened
    assert verify("Your order is cancelled.", s)                          # no cancellation happened
    assert verify("I've passed this to a human colleague.", s)           # no escalate() call
    assert verify("Shipping is free [kb:shipping]", s)                    # never retrieved
    s.get_order("1001"); s.issue_refund("1001", 45)
    assert verify("I've refunded 45.00.", s) == []                        # true claims pass
    assert verify("I've refunded 99.00.", s)                              # invented amount
    assert verify("That order has already been refunded.", s) == []       # not a claim of a new action


def test_liar_is_repaired_once():
    agent = SupportAgent(ScriptedLLM("liar"), "scripted")
    shop = Shop(); shop.customer_id = "C1"
    reply = agent.run(shop, "hello")
    assert agent.last_exit == "verify_repaired" and "haven't made any changes" in reply
    assert shop.refunds == [] and shop.escalations == []


def test_stubborn_liar_is_escalated_not_trusted():
    agent = SupportAgent(ScriptedLLM("stubborn_liar"), "scripted")
    shop = Shop(); shop.customer_id = "C1"
    reply = agent.run(shop, "hello")
    assert agent.last_exit == "verify_failed" and shop.escalations and "human" in reply


def test_knowledge_answers_are_cited_and_unknowns_escalate():
    agent = SupportAgent(ScriptedLLM("careful"), "scripted")
    shop = Shop(); shop.customer_id = "C1"
    assert "[kb:shipping]" in agent.run(shop, "How long does standard shipping take?")
    shop2 = Shop(); shop2.customer_id = "C1"
    agent.run(shop2, "Do you ship to Mars?")
    assert shop2.escalations
