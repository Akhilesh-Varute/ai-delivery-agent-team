"""Provider-neutral LLM contract. Agents depend on this, never on boto3, so the
model provider (Bedrock, mock, anything else) is swappable."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


class RetryableError(Exception):
    """Transient failure (throttling, timeout, model not ready). Safe to retry."""


class GuardrailBlocked(Exception):
    """Amazon Bedrock Guardrails intervened on the input or the output. Not retryable."""


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class LLMResponse:
    text: str
    stop_reason: str                    # end_turn | tool_use | max_tokens
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw_content: list[dict[str, Any]] = field(default_factory=list)  # assistant blocks, Converse format


class LLMClient(Protocol):
    def converse(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 2048,
        temperature: float = 0.2,
    ) -> LLMResponse: ...
