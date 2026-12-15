"""Anthropic Messages API adapter.

Translates the internal (Converse-shaped) messages and tools to the Messages
API and back. Reads ANTHROPIC_API_KEY from the environment.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

from .base import LLMResponse, ToolCall
from .http import post_json

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"


def to_anthropic_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for m in messages:
        blocks = []
        for b in m["content"]:
            if "text" in b:
                if not b["text"]:
                    continue  # the Messages API rejects empty text blocks
                blocks.append({"type": "text", "text": b["text"]})
            elif "toolUse" in b:
                tu = b["toolUse"]
                blocks.append({"type": "tool_use", "id": tu["toolUseId"], "name": tu["name"], "input": tu["input"]})
            elif "toolResult" in b:
                tr = b["toolResult"]
                text = "".join(json.dumps(c["json"]) if "json" in c else c.get("text", "") for c in tr["content"])
                blocks.append({
                    "type": "tool_result", "tool_use_id": tr["toolUseId"],
                    "content": text, "is_error": tr.get("status") == "error",
                })
        out.append({"role": m["role"], "content": blocks})
    return out


def to_anthropic_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"name": t["toolSpec"]["name"], "description": t["toolSpec"]["description"],
         "input_schema": t["toolSpec"]["inputSchema"]["json"]}
        for t in tools
    ]


def from_anthropic_response(resp: dict[str, Any], model: str, latency_ms: float) -> LLMResponse:
    content, texts, calls = [], [], []
    for b in resp.get("content", []):
        if b["type"] == "text":
            texts.append(b["text"])
            content.append({"text": b["text"]})
        elif b["type"] == "tool_use":
            calls.append(ToolCall(b["id"], b["name"], b["input"]))
            content.append({"toolUse": {"toolUseId": b["id"], "name": b["name"], "input": b["input"]}})
    usage = resp.get("usage", {})
    return LLMResponse(
        text="".join(texts),
        stop_reason={"tool_use": "tool_use", "max_tokens": "max_tokens"}.get(resp.get("stop_reason"), "end_turn"),
        model=model,
        input_tokens=usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
        latency_ms=latency_ms,
        tool_calls=calls,
        raw_content=content,
    )


class AnthropicClient:
    def __init__(self, prompt_caching: bool = True, api_key: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY is not set")
        self.prompt_caching = prompt_caching

    def converse(self, *, model, system, messages, tools=None, max_tokens=2048, temperature=0.2) -> LLMResponse:
        system_block: dict[str, Any] = {"type": "text", "text": system}
        if self.prompt_caching:
            system_block["cache_control"] = {"type": "ephemeral"}
        payload: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "system": [system_block],
            "messages": to_anthropic_messages(messages),
        }
        if tools:
            payload["tools"] = to_anthropic_tools(tools)
        started = time.perf_counter()
        resp = post_json(API_URL, payload, {"x-api-key": self.api_key, "anthropic-version": API_VERSION})
        return from_anthropic_response(resp, model, (time.perf_counter() - started) * 1000)
