"""Provider adapters: the same agent tool loop must work through every API.

A fake HTTP server records each request and answers in that provider's wire
format, so translation in both directions is tested without network access.
"""

import pytest

from agent_team.core.agent import Agent, Tool
from agent_team.core.telemetry import Telemetry
from agent_team.llm import anthropic_client, openai_client
from agent_team.llm.base import RetryableError
from agent_team.llm.http import RETRYABLE_STATUS

TOOL = Tool("add", "add two numbers", {"type": "object", "properties": {"a": {"type": "number"}, "b": {"type": "number"}}},
            lambda a, b: {"sum": a + b})


def run_agent(client):
    agent = Agent(name="analyst", role_prompt="Use tools.", model="m", llm=client, telemetry=Telemetry(), tools=[TOOL])
    return agent.run("What is 2 + 3?")


def test_anthropic_adapter_round_trip(monkeypatch):
    sent = []

    def fake_post(url, payload, headers, timeout=120):
        sent.append(payload)
        if len(sent) == 1:
            return {"content": [{"type": "text", "text": "Calling add."},
                                {"type": "tool_use", "id": "tu1", "name": "add", "input": {"a": 2, "b": 3}}],
                    "stop_reason": "tool_use", "usage": {"input_tokens": 50, "output_tokens": 10}}
        return {"content": [{"type": "text", "text": "The answer is 5."}],
                "stop_reason": "end_turn", "usage": {"input_tokens": 80, "output_tokens": 6}}

    monkeypatch.setattr(anthropic_client, "post_json", fake_post)
    text, _ = run_agent(anthropic_client.AnthropicClient(api_key="test"))

    assert text == "The answer is 5."
    assert sent[0]["tools"][0]["input_schema"]["type"] == "object"
    assert sent[0]["system"][0]["cache_control"] == {"type": "ephemeral"}
    tool_result = sent[1]["messages"][-1]["content"][0]
    assert tool_result == {"type": "tool_result", "tool_use_id": "tu1", "content": '{"sum": 5}', "is_error": False}


def test_openai_compatible_adapter_round_trip(monkeypatch):
    sent = []

    def fake_post(url, payload, headers, timeout=120):
        sent.append((url, payload))
        if len(sent) == 1:
            return {"choices": [{"finish_reason": "tool_calls", "message": {
                "content": None,
                "tool_calls": [{"id": "c1", "type": "function",
                                "function": {"name": "add", "arguments": '{"a": 2, "b": 3}'}}]}}],
                "usage": {"prompt_tokens": 40, "completion_tokens": 9}}
        return {"choices": [{"finish_reason": "stop", "message": {"content": "5"}}],
                "usage": {"prompt_tokens": 70, "completion_tokens": 1}}

    monkeypatch.setattr(openai_client, "post_json", fake_post)
    text, _ = run_agent(openai_client.OpenAICompatibleClient("http://localhost:11434/v1", api_key=""))

    assert text == "5"
    url, first = sent[0]
    assert url == "http://localhost:11434/v1/chat/completions"
    assert first["messages"][0] == {"role": "system", "content": "ROLE: analyst\nUse tools."}
    assert first["tools"][0]["function"]["name"] == "add"
    second = sent[1][1]["messages"]
    assert second[-2]["tool_calls"][0]["id"] == "c1"
    assert second[-1] == {"role": "tool", "tool_call_id": "c1", "content": '{"sum": 5}'}


def test_overload_and_rate_limit_are_retryable():
    assert {429, 529, 503} <= RETRYABLE_STATUS
    assert issubclass(RetryableError, Exception)


def test_anthropic_requires_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ValueError):
        anthropic_client.AnthropicClient()
