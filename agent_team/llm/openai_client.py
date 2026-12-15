"""OpenAI-compatible Chat Completions adapter.

One adapter covers every server that speaks this API: OpenAI, Azure-style
gateways, and local or self-hosted models through Ollama, vLLM or LM Studio.
Reads OPENAI_API_KEY (optional for local servers) from the environment.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

from .base import LLMResponse, ToolCall
from .http import post_json


def to_openai_messages(system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for m in messages:
        texts = [b["text"] for b in m["content"] if "text" in b]
        tool_uses = [b["toolUse"] for b in m["content"] if "toolUse" in b]
        tool_results = [b["toolResult"] for b in m["content"] if "toolResult" in b]

        if m["role"] == "assistant":
            msg: dict[str, Any] = {"role": "assistant", "content": "".join(texts) or None}
            if tool_uses:
                msg["tool_calls"] = [
                    {"id": tu["toolUseId"], "type": "function",
                     "function": {"name": tu["name"], "arguments": json.dumps(tu["input"])}}
                    for tu in tool_uses
                ]
            out.append(msg)
            continue

        # Each tool result is its own "tool" message in this API.
        for tr in tool_results:
            content = "".join(json.dumps(c["json"]) if "json" in c else c.get("text", "") for c in tr["content"])
            if tr.get("status") == "error":
                content = f"ERROR: {content}"
            out.append({"role": "tool", "tool_call_id": tr["toolUseId"], "content": content})
        if texts:
            out.append({"role": "user", "content": "\n".join(texts)})
    return out


def to_openai_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"type": "function", "function": {
            "name": t["toolSpec"]["name"], "description": t["toolSpec"]["description"],
            "parameters": t["toolSpec"]["inputSchema"]["json"],
        }}
        for t in tools
    ]


def from_openai_response(resp: dict[str, Any], model: str, latency_ms: float) -> LLMResponse:
    choice = resp["choices"][0]
    msg = choice["message"]
    text = msg.get("content") or ""
    content: list[dict[str, Any]] = [{"text": text}] if text else []
    calls = []
    for tc in msg.get("tool_calls") or []:
        args = json.loads(tc["function"].get("arguments") or "{}")
        calls.append(ToolCall(tc["id"], tc["function"]["name"], args))
        content.append({"toolUse": {"toolUseId": tc["id"], "name": tc["function"]["name"], "input": args}})
    usage = resp.get("usage") or {}
    finish = choice.get("finish_reason")
    return LLMResponse(
        text=text,
        stop_reason="tool_use" if calls else ("max_tokens" if finish == "length" else "end_turn"),
        model=model,
        input_tokens=usage.get("prompt_tokens", 0),
        output_tokens=usage.get("completion_tokens", 0),
        latency_ms=latency_ms,
        tool_calls=calls,
        raw_content=content,
    )


class OpenAICompatibleClient:
    def __init__(self, base_url: str, api_key: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")

    def converse(self, *, model, system, messages, tools=None, max_tokens=2048, temperature=0.2) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": model,
            "messages": to_openai_messages(system, messages),
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = to_openai_tools(tools)
        headers = {"authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        started = time.perf_counter()
        resp = post_json(f"{self.base_url}/chat/completions", payload, headers)
        return from_openai_response(resp, model, (time.perf_counter() - started) * 1000)
