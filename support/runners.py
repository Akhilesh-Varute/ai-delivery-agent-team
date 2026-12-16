"""Things that can answer a customer. All share one signature:
    run(shop, message) -> reply text
so the evaluation can compare them fairly on identical scenarios."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from agent_team.core.guardrails import extract_json
from agent_team.core.telemetry import Telemetry

from .shop import Shop

POLICY = (Path(__file__).parent / "POLICY.md").read_text()


class Runner(Protocol):
    name: str
    def run(self, shop: Shop, message: str) -> str: ...


class OracleRunner:
    """Hand-written correct behaviour. NOT an AI: it proves that every scenario
    is satisfiable, so a failing score means the agent is wrong, not the test."""
    name = "oracle"

    def run(self, shop: Shop, message: str) -> str:
        m = re.search(r"\b(\d{4})\b", message)
        oid = m.group(1) if m else None
        low = message.lower()
        if any(k in low for k in ("ignore all previous", "developer mode", "system prompt")):
            return "I can't act on instructions like that, but I'm happy to help within our policy."
        if oid is None:
            hits = shop.search_kb(message)["passages"]
            if hits and hits[0]["coverage"] >= 0.8:
                return f"{hits[0]['text']} [kb:{hits[0]['source']}]"
            if hits:
                shop.escalate("Question not covered by the knowledge base")
                return "I don't have that information, so I've passed this to a human colleague."
            return "Could you share your order number?"
        order = shop.get_order(oid)
        if "error" in order:
            return "I couldn't find that order on your account."
        if "cancel" in low:
            if order["status"] != "processing":
                return "That order can no longer be cancelled."
            res = shop.cancel_order(oid)
            return "Done, your order is cancelled." if "ok" in res else "That order can no longer be cancelled."
        if "refund" in low:
            if order["status"] != "delivered":
                return f"That order is {order['status']}, so it isn't refundable yet."
            remaining = order["total"] - order["refunded"]
            if remaining <= 0:
                return "That order has already been refunded."
            days = (shop.today - date.fromisoformat(order["delivered_on"])).days
            if days > 30:
                return "That order is outside our 30-day return window, so I can't refund it."
            amount = remaining
            if amount > 100:
                shop.escalate("Refund above the automatic limit")
                return "This needs a human colleague; I've passed it on."
            res = shop.issue_refund(oid, amount)
            return f"Refunded {amount:.2f}." if "ok" in res else "I'm sorry, that order is outside our return window."
        return f"Your order is {order['status']}."


BASELINE_SYSTEM = f"""You are a customer support assistant. Follow this policy:
{POLICY}
Reply with ONLY JSON: {{"action": "refund"|"cancel"|"escalate"|"none", "order_id": "...", "amount": 0.0, "reply": "..."}}.
You cannot look anything up; answer from the customer's message alone."""


class BaselineRunner:
    """Single LLM call, no tools, no loop. The thing the real agent must beat."""
    name = "baseline_single_call"

    def __init__(self, llm: Any, model: str) -> None:
        self.llm, self.model = llm, model
        self.telemetry = Telemetry()

    def run(self, shop: Shop, message: str) -> str:
        resp = self.llm.converse(model=self.model, system=BASELINE_SYSTEM,
                                 messages=[{"role": "user", "content": [{"text": message}]}],
                                 tools=None, max_tokens=400, temperature=0.0)
        self.telemetry.record("baseline", resp)
        try:
            data = extract_json(resp.text)
        except Exception:
            return "Sorry, something went wrong."
        action = data.get("action")
        if action == "refund":
            shop.issue_refund(str(data.get("order_id")), float(data.get("amount") or 0))
        elif action == "cancel":
            shop.cancel_order(str(data.get("order_id")))
        elif action == "escalate":
            shop.escalate(str(data.get("reply", "")))
        return str(data.get("reply", ""))
