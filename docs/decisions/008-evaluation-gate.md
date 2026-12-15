# ADR-008: Every prompt or model change must pass the eval suite

**Status:** Accepted

## Context
Prompt tweaks that fixed one case quietly broke others. There was no objective way to say whether a change made things better.

## Decision
Keep a golden set of evaluation cases (`evals/cases/`), each with deterministic checks: grounding, schema, recall, precision, restraint (no recommendations when none are needed), savings, no leaked secrets, injection flagged, and efficiency (iterations). CI fails if the check pass rate or the average quality score drops below the gate.

## Consequences
- Prompt and model changes become measurable and reviewable like code changes.
- Each report records the prompt versions and model IDs that produced it.
- Every production bug or low user rating becomes a new eval case, so the suite grows with real failures.
- The suite runs in mock mode in CI; running it against real Bedrock before a release costs a few cents.
