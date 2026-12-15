"""Amazon Bedrock client using the Converse API (model-agnostic request shape,
native tool use, token usage in every response)."""

from __future__ import annotations

import time
from typing import Any

from .base import GuardrailBlocked, LLMResponse, RetryableError, ToolCall

RETRYABLE_CODES = {
    "ThrottlingException",
    "ServiceUnavailableException",
    "ModelTimeoutException",
    "ModelNotReadyException",
    "InternalServerException",
}


class BedrockClient:
    def __init__(
        self, region: str, prompt_caching: bool = True, guardrail_id: str = "", guardrail_version: str = "DRAFT"
    ) -> None:
        import boto3
        from botocore.config import Config

        # SDK-level retries off: retries are owned by ResilientClient so they
        # are observable and consistent across providers.
        self._client = boto3.client(
            "bedrock-runtime",
            region_name=region,
            config=Config(retries={"max_attempts": 1}, read_timeout=120),
        )
        self.prompt_caching = prompt_caching
        self.guardrail_id = guardrail_id
        self.guardrail_version = guardrail_version

    def converse(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 2048,
        temperature: float = 0.2,
    ) -> LLMResponse:
        from botocore.exceptions import ClientError

        system_blocks: list[dict[str, Any]] = [{"text": system}]
        if self.prompt_caching:
            # Cache the stable prefix (role prompt + playbook) across loop iterations.
            system_blocks.append({"cachePoint": {"type": "default"}})

        request: dict[str, Any] = {
            "modelId": model,
            "system": system_blocks,
            "messages": messages,
            "inferenceConfig": {"maxTokens": max_tokens, "temperature": temperature},
        }
        if tools:
            request["toolConfig"] = {"tools": tools}
        if self.guardrail_id:
            # Managed safety layer on top of the in-code guardrails:
            # prompt-attack filter on input, PII masking/blocking on both sides.
            request["guardrailConfig"] = {
                "guardrailIdentifier": self.guardrail_id,
                "guardrailVersion": self.guardrail_version,
                "trace": "enabled",
            }

        started = time.perf_counter()
        try:
            resp = self._client.converse(**request)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in RETRYABLE_CODES:
                raise RetryableError(code) from exc
            raise
        latency = (time.perf_counter() - started) * 1000

        if resp.get("stopReason") == "guardrail_intervened":
            raise GuardrailBlocked("Amazon Bedrock Guardrails blocked this request or response")

        content = resp["output"]["message"]["content"]
        text = "".join(block.get("text", "") for block in content)
        tool_calls = [
            ToolCall(id=b["toolUse"]["toolUseId"], name=b["toolUse"]["name"], input=b["toolUse"]["input"])
            for b in content
            if "toolUse" in b
        ]
        usage = resp.get("usage", {})
        return LLMResponse(
            text=text,
            stop_reason=resp.get("stopReason", "end_turn"),
            model=model,
            input_tokens=usage.get("inputTokens", 0),
            output_tokens=usage.get("outputTokens", 0),
            latency_ms=latency,
            tool_calls=tool_calls,
            raw_content=content,
        )
