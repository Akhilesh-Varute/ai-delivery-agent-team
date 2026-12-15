# ADR-003: A team of specialised agents instead of one large prompt

**Status:** Accepted

## Context
Version 1 sent all the data in one prompt and asked for recommendations. It produced wrong arithmetic, occasional invented resources, invalid JSON, and quality that varied from run to run with no way to tell which part had failed.

## Decision
Split the work across five agents with one responsibility each (summarizer, planner, analyst, generator, reviewer), coordinated by a supervisor that owns all loops and passes structured data between them.

## Alternatives considered
- **One prompt with more instructions:** the prompt grew, and each fix regressed something else.
- **A fully autonomous agent that picks its own steps:** flexible, but hard to test, bound in cost, or explain.

## Consequences
- Each agent can be prompted, tested, evaluated and routed to a model on its own.
- Failures are attributable to a single step in the trace.
- More model calls per request, offset by smaller contexts and model routing.
- The supervisor's control flow is deterministic, so runs are reproducible and testable.
