"""Full pipeline in mock mode: proves the team recovers from failures and
gets cheaper on the second run because of what it learned on the first."""

import json
from dataclasses import replace

import pytest

from agent_team.config import load_settings
from agent_team.core.agent import Agent, LoopLimitReached, Tool
from agent_team.core.telemetry import Telemetry
from agent_team.llm import ResilientClient, RetryableError
from agent_team.llm.base import LLMResponse, ToolCall
from agent_team.llm.mock_client import MockLLMClient
from agent_team.orchestrator import Orchestrator


@pytest.fixture
def records():
    with open("examples/cloud_inventory.json", encoding="utf-8") as fh:
        return json.load(fh)


def make_orchestrator(tmp_path):
    settings = replace(load_settings(), provider="mock", playbook_path=str(tmp_path / "playbook.json"))
    llm = ResilientClient(MockLLMClient(), sleep=lambda _s: None)
    return Orchestrator(settings, llm=llm)


def test_team_learns_between_runs(tmp_path, records):
    first = make_orchestrator(tmp_path).run(records, "cut cost")
    second = make_orchestrator(tmp_path).run(records, "cut cost")

    assert first.loop.break_reason.value == "QUALITY_MET"
    assert len(first.loop.iterations) == 2
    assert len(first.new_lessons) == 2

    assert len(second.loop.iterations) == 1
    assert second.telemetry.total_tokens < first.telemetry.total_tokens
    assert all("evidence" in r for r in second.generated["recommendations"])


def test_output_is_grounded_and_pii_free(tmp_path, records):
    result = make_orchestrator(tmp_path).run(records, "cut cost")
    known = {r["resource_id"] for r in records}
    blob = json.dumps(result.generated)
    assert all(r["resource_id"] in known for r in result.generated["recommendations"])
    assert "@example.com" not in blob and "123456789012" not in blob


def test_retry_gives_up_after_cap():
    class AlwaysThrottled:
        def converse(self, **_):
            raise RetryableError("ThrottlingException")

    client = ResilientClient(AlwaysThrottled(), max_retries=3, sleep=lambda _s: None)
    with pytest.raises(RetryableError):
        client.converse(model="m", system="s", messages=[])
    assert client.retry_count == 3


def test_tool_loop_has_a_safety_cap():
    class ToolHappyModel:
        def converse(self, **_):
            return LLMResponse(
                text="", stop_reason="tool_use", model="m",
                tool_calls=[ToolCall("t", "noop", {})],
                raw_content=[{"toolUse": {"toolUseId": "t", "name": "noop", "input": {}}}],
            )

    agent = Agent(
        name="analyst", role_prompt="", model="m", llm=ToolHappyModel(), telemetry=Telemetry(),
        tools=[Tool("noop", "does nothing", {"type": "object"}, lambda: {})], max_tool_steps=3,
    )
    with pytest.raises(LoopLimitReached):
        agent.run("go")
