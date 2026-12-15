"""Context-window management for large cloud datasets.

Sending a whole account inventory in one prompt is slow, expensive and degrades
answer quality. Records are packed into token-bounded chunks, summarised in
parallel-friendly 'map' calls on a fast model, then 'reduced' by the analyst.
"""

from __future__ import annotations

import json
from typing import Any


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)  # ~4 chars/token heuristic; fine for budgeting


def chunk_records(records: list[dict[str, Any]], token_limit: int) -> list[list[dict[str, Any]]]:
    chunks: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    used = 0
    for record in records:
        cost = estimate_tokens(json.dumps(record))
        if current and used + cost > token_limit:  # break chunk when full
            chunks.append(current)
            current, used = [], 0
        current.append(record)
        used += cost
    if current:
        chunks.append(current)
    return chunks
