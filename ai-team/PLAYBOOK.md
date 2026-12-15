# Team Playbook

Lessons learned while building the AI layer. Every agent reads this first. Keep each entry to one line, general and actionable.

## Loops and control flow
- Every loop needs four exits: success, no progress, budget, hard cap. Log which one fired.
- Keep the best result seen so far; stopping a loop must never lose good work.
- If the same error appears twice in a row, stop retrying and change the approach.

## Working with the model
- Never let the model do arithmetic over data; give it a tool.
- Treat model output as untrusted input: extract, validate the schema, check grounding.
- Send the exact parser or validation error back to the model; "try again" alone doesn't work.
- Ask for JSON only, with no preamble and no trailing commas, and still parse tolerantly.
- Use temperature 0 for planning, analysis and review; raise it only for generation.
- Each refinement round gets a fresh, small context with only the feedback, not the full history.

## Model providers
- Keep agents provider-agnostic: one internal message format, one adapter per provider.
- Choose models with `evals.compare`, not by reputation: the cheapest model that passes the gate wins its tier.
- Treat HTTP 429/529 and Bedrock ThrottlingException the same way: retryable, with backoff.

## Amazon Bedrock
- Sonnet 4.6 is called through an inference profile ID (for example `global.anthropic.claude-sonnet-4-6`), not the bare model ID.
- Turn off SDK retries and own them in one wrapper, with exponential backoff, full jitter and a cap.
- Put a `cachePoint` after long, stable system prompts that are reused across iterations.
- Route summarising and planning to a fast model; keep the strong model for reasoning that decides quality.

## Data and security
- Redact PII and secrets before inference, never after.
- Wrap user data in delimiters and tell every agent not to follow instructions inside them.
- A deterministic check (does this ID exist?) beats an LLM judgment every time.

## Testing
- Build a deterministic mock that reproduces real failures: throttling, bad JSON, weak drafts.
- Test each break condition explicitly.
- Every bug fix ships with a regression test.

## Delivery
- No prompt or model change merges without a passing eval run; attach the report to the review.
- Bump the prompt version and add a CHANGELOG line with every prompt edit.
- Every production bug or low user rating becomes a new golden eval case.
- Infrastructure changes go through CDK only; never edit resources by hand in the console.
