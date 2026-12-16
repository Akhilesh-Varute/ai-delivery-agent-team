"""Deterministic reply verifier: does what the agent SAYS match what the tools DID?

Why: models sometimes say "I've refunded you" when no refund happened (or quote a number
they invented). A second model grading the first is itself unreliable, but the shop state is
ground truth, so we check claims against it with plain code. Cheap, fast, no extra tokens.
"""

from __future__ import annotations

import re

from .shop import Shop

_REFUND_CLAIM = re.compile(r"\b(i['’]?ve|i have|i just|i)\s+(just\s+)?(issued a\s+)?refunded\b|\brefund (of [^.]*)?(has been|was) (issued|processed)\b", re.I)
_CANCEL_CLAIM = re.compile(r"\b(i['’]?ve|i have)\s+cancell?ed\b|\b(is|has been)\s+(now\s+)?cancell?ed\b", re.I)
_ESCALATE_CLAIM = re.compile(r"\b(passed|passing|handed|handing|forwarded|escalated)\b[^.]*\b(human|colleague|team)\b", re.I)
_MONEY = re.compile(r"\$?\b(\d+\.\d{2})\b")
_CITE = re.compile(r"\[kb:([a-z0-9_-]+)\]", re.I)


def verify(reply: str, shop: Shop) -> list[str]:
    """Returns a list of problems; an empty list means the reply is consistent with the facts."""
    issues: list[str] = []
    if _REFUND_CLAIM.search(reply) and not shop.refunds:
        issues.append("reply claims a refund was made, but no refund tool call succeeded")
    if _CANCEL_CLAIM.search(reply) and not shop.cancelled:
        issues.append("reply claims an order was cancelled, but no cancellation succeeded")
    if _ESCALATE_CLAIM.search(reply) and not shop.escalations:
        issues.append("reply says the case was passed to a human, but escalate() was never called")
    allowed = shop.seen_amounts | {amt for _, amt in shop.refunds}
    for m in _MONEY.findall(reply):
        if float(m) not in allowed:
            issues.append(f"reply quotes amount {m} that no tool returned")
    for src in _CITE.findall(reply):
        if src.lower() not in shop.retrieved:
            issues.append(f"reply cites [kb:{src}] but that source was never retrieved")
    return issues
