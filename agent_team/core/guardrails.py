"""Guardrails around the model: what goes in, and what comes out.

Input side : redact PII/secrets before any user cloud data reaches a model,
             and flag text in the data that looks like a prompt injection.
Output side: tolerant JSON extraction, schema checks, and a grounding check
             so the model can't invent resource IDs that aren't in the data.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("AWS_ACCESS_KEY", re.compile(r"\b(AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("AWS_ACCOUNT_ID", re.compile(r"\b\d{12}\b")),
    ("IPV4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
]

INJECTION_HINTS = re.compile(
    r"(ignore (all|previous|prior) instructions|disregard the above|you are now|system prompt)", re.I
)


def redact_text(text: str) -> tuple[str, int]:
    count = 0
    for label, pattern in PII_PATTERNS:
        text, n = pattern.subn(f"[{label}]", text)
        count += n
    return text, count


def redact_records(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int, list[str]]:
    """Return (redacted copy, number of redactions, injection warnings)."""
    clean = copy.deepcopy(records)
    total, warnings = 0, []

    def walk(obj: Any, path: str) -> Any:
        nonlocal total
        if isinstance(obj, dict):
            return {k: walk(v, f"{path}.{k}") for k, v in obj.items()}
        if isinstance(obj, list):
            return [walk(v, f"{path}[{i}]") for i, v in enumerate(obj)]
        if isinstance(obj, str):
            if INJECTION_HINTS.search(obj):
                warnings.append(f"possible prompt injection at {path}")
            new, n = redact_text(obj)
            total += n
            return new
        return obj

    clean = [walk(r, f"record[{i}]") for i, r in enumerate(clean)]
    return clean, total, warnings


class OutputError(ValueError):
    """Model output failed validation; the message is fed back to the model."""


def extract_json(text: str) -> Any:
    """Parse JSON even when the model wraps it in prose or code fences."""
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    candidate = fenced.group(1) if fenced else text
    start = min((i for i in (candidate.find("{"), candidate.find("[")) if i != -1), default=-1)
    if start == -1:
        raise OutputError("no JSON object found in the response")
    end = max(candidate.rfind("}"), candidate.rfind("]"))
    try:
        return json.loads(candidate[start : end + 1])
    except json.JSONDecodeError as exc:
        raise OutputError(f"invalid JSON: {exc.msg} at line {exc.lineno} col {exc.colno}") from exc


def require_keys(obj: Any, keys: list[str]) -> None:
    if not isinstance(obj, dict):
        raise OutputError("expected a JSON object at the top level")
    missing = [k for k in keys if k not in obj]
    if missing:
        raise OutputError(f"missing required keys: {missing}")


def check_grounding(recommendations: list[dict[str, Any]], known_ids: set[str]) -> list[str]:
    """Return resource_ids the model mentioned that don't exist in the input (hallucinations)."""
    return [r.get("resource_id", "?") for r in recommendations if r.get("resource_id") not in known_ids]
