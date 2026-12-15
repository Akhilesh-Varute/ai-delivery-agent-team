# ADR-009: A provider-agnostic model layer, with models chosen by evaluation

**Status:** Accepted

## Context
Production runs on Amazon Bedrock (ADR-001), but the model landscape changes every few months, prices fall, and some customers or environments need a different provider, or a local model for data that may not leave a network. Hard-wiring one vendor's API into the agents would make every such change a rewrite.

## Decision
- Agents depend on one internal contract (`LLMClient`) and one message format (the Converse shape, which is already provider-neutral).
- Each provider is a thin adapter that translates messages, tools and usage in both directions:
  - **Amazon Bedrock** (Converse API, Bedrock Guardrails)
  - **Anthropic API** (Messages API)
  - **OpenAI-compatible** (OpenAI, Ollama, vLLM, LM Studio and other servers that speak Chat Completions)
  - **Mock** (offline and deterministic, for tests and CI)
- Provider and models are configuration (`PROVIDER`, `PRIMARY_MODEL`, `FAST_MODEL`).
- Models are chosen with `python -m evals.compare`: the same golden cases and checks for every candidate. The cheapest model that passes the gate wins its tier.

## Alternatives considered
- **Use one vendor SDK everywhere:** least code today, highest switching cost tomorrow.
- **A third-party abstraction framework:** fast to start, but adds a large dependency and hides the request details that matter for debugging, caching and cost.

## Consequences
- Switching or adding a provider is an adapter plus an eval run, with no change to agents, loops, guardrails or memory.
- Retries behave the same everywhere: Bedrock throttling and HTTP 429/529 both map to `RetryableError`.
- Platform-specific features stay in their adapter (Bedrock Guardrails, prompt caching syntax), so their absence elsewhere is explicit.
- Adapters are tested with recorded wire formats, without network access.
