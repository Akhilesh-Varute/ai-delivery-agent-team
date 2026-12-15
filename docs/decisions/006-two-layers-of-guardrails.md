# ADR-006: In-code guardrails plus Amazon Bedrock Guardrails

**Status:** Accepted

## Context
User cloud data contains emails, account IDs, IP addresses and free-text tags, and could contain secrets or text written to manipulate the model.

## Decision
Two independent layers:
1. **In code, before any model call:** redact PII and secrets, flag instruction-like text, wrap data in `<data>` tags, and check after generation that every resource ID exists in the input (grounding).
2. **Amazon Bedrock Guardrails on every call:** a prompt-attack filter on input; block AWS keys and passwords; anonymise emails and IP addresses.

## Consequences
- Defence in depth: a gap in one layer is covered by the other.
- The in-code layer runs in tests and in mock mode, so it is verified in CI.
- The managed layer is configured in the CDK stack and versioned with it.
- A guardrail intervention returns HTTP 422 and is counted in the `GuardrailBlocks` metric.
