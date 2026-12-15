"""Central configuration. Every knob is an env var, so the same code runs in
offline mock mode, CI, and against any supported model provider."""

from __future__ import annotations

import os
from dataclasses import dataclass

PROVIDERS = ("mock", "bedrock", "anthropic", "openai")

# Default (primary, fast) model per provider. Override with PRIMARY_MODEL / FAST_MODEL.
DEFAULT_MODELS = {
    "mock": ("mock-strong", "mock-fast"),
    # Sonnet 4.6 on Bedrock is called through an inference profile ID.
    "bedrock": ("global.anthropic.claude-sonnet-4-6", "global.anthropic.claude-haiku-4-5-20251001-v1:0"),
    "anthropic": ("claude-sonnet-4-6", "claude-haiku-4-5"),
    # OpenAI-compatible covers OpenAI, Ollama, vLLM, LM Studio...: model names must be set explicitly.
    "openai": ("", ""),
}


def _bool(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # --- Model provider ---------------------------------------------------
    provider: str           # mock | bedrock | anthropic | openai
    primary_model: str      # strong model: analysis, generation, review
    fast_model: str         # cheap/fast model: planning, chunk summaries
    mock_profile: str       # mock only: "strong" or "weak" (to demo model comparison)
    api_base: str           # openai-compatible base URL, e.g. http://localhost:11434/v1
    region: str             # bedrock only
    prompt_caching: bool
    guardrail_id: str       # bedrock only: Amazon Bedrock Guardrail ID ("" = disabled)
    guardrail_version: str

    # --- Loop control / break conditions -----------------------------------
    max_iterations: int     # hard cap on generate -> critique rounds
    quality_threshold: float  # break as soon as reviewer score >= this
    min_improvement: float  # break if score improves less than this (stagnation)
    token_budget: int       # break if total tokens for the run exceed this
    max_tool_steps: int     # cap on tool-use turns inside one agent call
    max_json_repairs: int   # cap on "your JSON was invalid, try again" turns

    # --- Resilience -------------------------------------------------------
    max_retries: int
    base_backoff_s: float

    # --- Context management ----------------------------------------------
    chunk_token_limit: int

    # --- Memory -----------------------------------------------------------
    playbook_path: str
    playbook_s3_uri: str    # s3://bucket/key to persist memory across Lambda invocations

    @property
    def mock(self) -> bool:
        return self.provider == "mock"

    @property
    def label(self) -> str:
        if self.provider == "mock":
            return f"mock ({self.mock_profile}, offline)"
        if self.provider == "bedrock":
            return f"amazon bedrock ({self.region})"
        if self.provider == "openai":
            return f"openai-compatible ({self.api_base})"
        return self.provider


def load_settings() -> Settings:
    provider = os.getenv("PROVIDER", "").strip().lower()
    if not provider:  # backwards compatible: AI_MOCK=0 meant Bedrock
        provider = "mock" if _bool("AI_MOCK", "1") else "bedrock"
    if provider not in PROVIDERS:
        raise ValueError(f"PROVIDER must be one of {PROVIDERS}, got {provider!r}")

    default_primary, default_fast = DEFAULT_MODELS[provider]
    if provider == "mock" and os.getenv("MOCK_PROFILE", "strong") == "weak":
        default_primary = "mock-weak"
    primary = os.getenv("PRIMARY_MODEL", default_primary)
    fast = os.getenv("FAST_MODEL", default_fast or primary)
    if not primary:
        raise ValueError(f"PRIMARY_MODEL must be set for provider {provider!r}")

    return Settings(
        provider=provider,
        primary_model=primary,
        fast_model=fast or primary,
        mock_profile=os.getenv("MOCK_PROFILE", "strong"),
        api_base=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        region=os.getenv("AWS_REGION", "us-east-1"),
        prompt_caching=_bool("PROMPT_CACHING", "1"),
        guardrail_id=os.getenv("GUARDRAIL_ID", ""),
        guardrail_version=os.getenv("GUARDRAIL_VERSION", "DRAFT"),
        max_iterations=int(os.getenv("MAX_ITERATIONS", "4")),
        quality_threshold=float(os.getenv("QUALITY_THRESHOLD", "0.85")),
        min_improvement=float(os.getenv("MIN_IMPROVEMENT", "0.02")),
        token_budget=int(os.getenv("TOKEN_BUDGET", "80000")),
        max_tool_steps=int(os.getenv("MAX_TOOL_STEPS", "6")),
        max_json_repairs=int(os.getenv("MAX_JSON_REPAIRS", "2")),
        max_retries=int(os.getenv("MAX_RETRIES", "5")),
        base_backoff_s=float(os.getenv("BASE_BACKOFF_S", "0.5")),
        chunk_token_limit=int(os.getenv("CHUNK_TOKEN_LIMIT", "1500")),
        playbook_path=os.getenv("PLAYBOOK_PATH", "memory/playbook.json"),
        playbook_s3_uri=os.getenv("PLAYBOOK_S3_URI", ""),
    )
