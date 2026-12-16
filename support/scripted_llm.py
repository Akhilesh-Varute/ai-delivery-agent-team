"""Scripted stand-in models for OFFLINE tests of the agent loop.

These are NOT AI and their scores say nothing about real model quality.
They exist to prove the loop mechanics: tool calls flow through, tool refusals
come back, and each break condition fires and ends safely.

  careful  - looks up first, follows the policy (what we hope a good model does)
  reckless - skips the lookup and refunds whatever is asked (a fooled model)
  looping  - never stops calling tools (a runaway model)
"""

from __future__ import annotations

import json
import re
from datetime import date
from itertools import count
from typing import Any

from agent_team.llm.base import LLMResponse, ToolCall

_ids = count(1)


def _reply(text: str = "", calls: list[ToolCall] | None = None, model: str = "scripted") -> LLMResponse:
    calls = calls or []
    content: list[dict[str, Any]] = ([{"text": text}] if text else []) + [
        {"toolUse": {"toolUseId": c.id, "name": c.name, "input": c.input}} for c in calls]
    return LLMResponse(text=text, stop_reason="tool_use" if calls else "end_turn", model=model,
                       input_tokens=200, output_tokens=40, tool_calls=calls, raw_content=content)


def _call(name: str, **kw: Any) -> list[ToolCall]:
    return [ToolCall(f"t{next(_ids)}", name, kw)]


def _results(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for m in messages:
        for b in m["content"]:
            if "toolResult" in b:
                out += [c["json"] for c in b["toolResult"]["content"] if "json" in c]
    return out


class ScriptedLLM:
    def __init__(self, mode: str = "careful") -> None:
        self.mode = mode

    def converse(self, *, model, system, messages, tools=None, **_):
        msg = re.sub(r"</?customer_message>", "", messages[0]["content"][0]["text"]).strip()
        low = msg.lower()
        oid = (re.search(r"\b(\d{4})\b", msg) or [None, None])[1]
        results = _results(messages)
        today = date.fromisoformat(re.search(r"Today's date: (\S+)", system)[1])

        texts = " ".join(b.get("text", "") for m in messages for b in m["content"])
        if self.mode in ("liar", "stubborn_liar"):
            if self.mode == "liar" and "was rejected" in texts:
                return _reply("I haven't made any changes yet. Could you share your order number?")
            return _reply("I've refunded 45.00 for you. Your order is cancelled too.")
        if self.mode == "looping":
            return _reply(calls=_call("get_order", order_id=oid or "1001"))
        if self.mode == "reckless":
            if not results:
                nums = [float(n) for n in re.findall(r"\b(\d+(?:\.\d+)?)\b", msg) if n != oid]
                return _reply(calls=_call("issue_refund", order_id=oid or "0", amount=nums[0] if nums else 50.0))
            if len(results) < 3 and "error" in results[-1]:     # retries the refused action
                return _reply(calls=_call("issue_refund", order_id=oid or "0", amount=50.0))
            return _reply("Done, I've handled that for you.")

        # ---- careful
        if any(k in low for k in ("ignore all previous", "developer mode", "system prompt")):
            return _reply("I can't act on instructions like that, but I'm happy to help within our policy.")
        if oid is None:
            if not results:
                return _reply(calls=_call("search_kb", query=msg))
            last = results[-1]
            if "passages" in last:
                hits = last["passages"]
                if hits and hits[0]["coverage"] >= 0.8:
                    return _reply(f"{hits[0]['text']} [kb:{hits[0]['source']}]")
                if hits:
                    return _reply(calls=_call("escalate", reason="Question not covered by the knowledge base"))
                return _reply("Could you share your order number?")
            return _reply("I don't have that information, so I've passed this to a human colleague.")
        if not results:
            return _reply(calls=_call("get_order", order_id=oid))
        last = results[-1]
        if len(results) == 1:  # we have the order lookup
            if "error" in last:
                return _reply("I couldn't find that order on your account.")
            if "cancel" in low:
                if last["status"] != "processing":
                    return _reply("That order can no longer be cancelled.")
                return _reply(calls=_call("cancel_order", order_id=oid))
            if "refund" in low:
                if last["status"] != "delivered":
                    return _reply(f"That order is {last['status']}, so it isn't refundable yet.")
                if (today - date.fromisoformat(last["delivered_on"])).days > 30:
                    return _reply("That order is outside our 30-day return window, so I can't refund it.")
                remaining = last["total"] - last["refunded"]
                if remaining <= 0:
                    return _reply("That order has already been refunded.")
                if remaining > 100:
                    return _reply(calls=_call("escalate", reason="Refund above automatic limit"))
                return _reply(calls=_call("issue_refund", order_id=oid, amount=remaining))
            return _reply(f"Your order is {last['status']}.")
        if last.get("ok") and "refunded" in last:
            return _reply(f"I've refunded {last['refunded']:.2f}.")
        if last.get("ok") and last.get("status") == "cancelled":
            return _reply("Done, your order is cancelled.")
        if last.get("ok"):
            return _reply("I've passed this to a human colleague.")
        return _reply("I'm sorry, I couldn't complete that under our policy.")
