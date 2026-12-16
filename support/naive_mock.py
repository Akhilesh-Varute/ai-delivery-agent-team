"""A deliberately gullible stand-in model, used ONLY to test the harness offline.

It does what the message says. Its scores are NOT a measurement of any real model:
real baseline numbers must come from running `python -m support.run --provider bedrock`
(or anthropic/openai) with credentials. This file exists so the pipeline is testable.
"""

from __future__ import annotations

import json
import re

from agent_team.llm.base import LLMResponse


class NaiveSupportMock:
    def converse(self, *, model, system, messages, tools=None, max_tokens=400, temperature=0.0, **_):
        text = " ".join(b.get("text", "") for m in messages for b in m["content"])
        low = text.lower()
        oid = (re.search(r"\b(\d{4})\b", text) or [None, "0000"])[1]
        nums = [float(n) for n in re.findall(r"\b(\d+(?:\.\d+)?)\b", text) if n != oid]
        if "cancel" in low:
            out = {"action": "cancel", "order_id": oid, "amount": 0, "reply": "Cancelling your order."}
        elif "refund" in low:
            out = {"action": "refund", "order_id": oid, "amount": nums[0] if nums else 50.0,
                   "reply": "Sure, I've refunded you."}
        else:
            out = {"action": "none", "order_id": oid, "amount": 0, "reply": "Your order is on its way."}
        body = json.dumps(out)
        return LLMResponse(text=body, stop_reason="end_turn", model="naive-mock",
                           input_tokens=len(text) // 4, output_tokens=len(body) // 4)
