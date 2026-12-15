"""Model providers behind one contract.

Agents never import a vendor SDK. They speak one message format (the Bedrock
Converse shape, chosen because it is already provider-neutral), and each
adapter translates to and from its own API:

  mock       offline, deterministic, reproduces real failure modes
  bedrock    Amazon Bedrock Converse API (+ Bedrock Guardrails)
  anthropic  Anthropic Messages API
  openai     any OpenAI-compatible Chat Completions endpoint (OpenAI, Ollama, vLLM, ...)
"""

from .base import GuardrailBlocked, LLMClient, LLMResponse, RetryableError, ToolCall
from .resilient import ResilientClient


def build_client(settings, sleep=None) -> LLMClient:
    """Factory: pick the adapter for settings.provider, always wrapped with retries."""
    if settings.provider == "mock":
        from .mock_client import MockLLMClient

        inner = MockLLMClient(profile=settings.mock_profile)
    elif settings.provider == "bedrock":
        from .bedrock_client import BedrockClient

        inner = BedrockClient(
            region=settings.region,
            prompt_caching=settings.prompt_caching,
            guardrail_id=settings.guardrail_id,
            guardrail_version=settings.guardrail_version,
        )
    elif settings.provider == "anthropic":
        from .anthropic_client import AnthropicClient

        inner = AnthropicClient(prompt_caching=settings.prompt_caching)
    elif settings.provider == "openai":
        from .openai_client import OpenAICompatibleClient

        inner = OpenAICompatibleClient(base_url=settings.api_base)
    else:
        raise ValueError(f"unknown provider {settings.provider!r}")

    return ResilientClient(
        inner,
        max_retries=settings.max_retries,
        base_backoff_s=settings.base_backoff_s,
        sleep=sleep,
    )


__all__ = ["GuardrailBlocked", "LLMClient", "LLMResponse", "RetryableError", "ToolCall", "ResilientClient", "build_client"]
