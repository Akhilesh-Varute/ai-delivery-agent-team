"""Minimal JSON-over-HTTPS helper (stdlib only, so adapters add no dependencies)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from .base import RetryableError

RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504, 529}  # 529 = Anthropic "overloaded"


def post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float = 120) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={"content-type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        if exc.code in RETRYABLE_STATUS:
            raise RetryableError(f"HTTP {exc.code}: {detail}") from exc
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RetryableError(f"network error: {exc}") from exc
