"""Retry wrapper: exponential backoff with full jitter.

Lesson learned: Bedrock throttles bursts from parallel agents. Retrying
immediately makes it worse (thundering herd). Backoff + jitter spreads retries
out, and a hard retry cap guarantees the loop always terminates.
"""

from __future__ import annotations

import logging
import random
import time
from typing import Any, Callable

from .base import LLMClient, LLMResponse, RetryableError

log = logging.getLogger(__name__)


class ResilientClient:
    def __init__(
        self,
        inner: LLMClient,
        max_retries: int = 5,
        base_backoff_s: float = 0.5,
        max_backoff_s: float = 20.0,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self.inner = inner
        self.max_retries = max_retries
        self.base_backoff_s = base_backoff_s
        self.max_backoff_s = max_backoff_s
        self.sleep = sleep or time.sleep
        self.retry_count = 0

    def converse(self, **kwargs: Any) -> LLMResponse:
        attempt = 0
        while True:                                   # loop ...
            try:
                return self.inner.converse(**kwargs)  # ... break on success
            except RetryableError as exc:
                attempt += 1
                if attempt > self.max_retries:        # ... break on retry cap
                    log.error("giving up after %d retries: %s", self.max_retries, exc)
                    raise
                cap = min(self.max_backoff_s, self.base_backoff_s * (2 ** (attempt - 1)))
                delay = random.uniform(0, cap)        # full jitter
                self.retry_count += 1
                log.warning("retryable error (%s), attempt %d, sleeping %.2fs", exc, attempt, delay)
                self.sleep(delay)
