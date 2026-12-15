# ADR-002: Claude Sonnet 4.6 as primary model, Haiku 4.5 for fast steps

**Status:** Accepted

## Context
The pipeline has steps of very different difficulty. Summarising a chunk of data or drafting a plan is simple; analysing, generating and judging recommendations decides the quality of the output.

## Decision
- **Claude Sonnet 4.6** for the analyst, generator and reviewer.
- **Claude Haiku 4.5** for the summarizer and planner.
- Each prompt file declares a tier (`fast` or `primary`); config maps tiers to model IDs.
- Candidates for each tier are compared on the eval suite with `evals.compare` (ADR-009).
- Models are called through cross-region inference profile IDs (for example `global.anthropic.claude-sonnet-4-6`), which Sonnet 4.6 requires and which improve availability under load.

## Alternatives considered
- **Sonnet for everything:** simplest, but pays strong-model prices for simple steps.
- **Haiku for everything:** cheapest, but recommendation quality dropped below the eval gate. ✏️ *Add your measured numbers.*

## Consequences
- Lower cost per run with no loss of quality where it matters.
- Model IDs are environment variables, so a new model is trialled by changing config and running the eval suite (ADR-008).
- The IAM policy must allow both models' inference profiles and their underlying foundation models.
