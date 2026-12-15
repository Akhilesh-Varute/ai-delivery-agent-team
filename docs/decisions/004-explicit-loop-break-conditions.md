# ADR-004: Every loop has named break conditions

**Status:** Accepted

## Context
A generate-and-review loop that ran "until the reviewer approves" sometimes never stopped. Unbounded loops are a cost and reliability risk.

## Decision
Every loop declares its exits, and the exit taken is logged and reported:

| Loop | Exits |
|---|---|
| Refinement | `QUALITY_MET`, `STAGNATION`, `TOKEN_BUDGET`, `MAX_ITERATIONS` |
| Tool use | `end_turn`, `max_tool_steps` |
| JSON repair | valid output, `max_json_repairs` |
| Retry | success, `max_retries` |

The best result seen so far is always kept, so stopping never discards good work. All limits are configuration.

## Consequences
- Cost and latency per request are bounded.
- Break reasons are visible in logs and metrics, which shows where quality problems start.
- Each break condition has a unit test.
