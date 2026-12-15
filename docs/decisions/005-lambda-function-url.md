# ADR-005: Lambda Function URL instead of API Gateway

**Status:** Accepted

## Context
A full multi-agent run makes several sequential model calls and can take longer than API Gateway's default 29-second integration timeout.

## Decision
Expose the function through a Lambda Function URL with `AWS_IAM` auth and a 5-minute timeout. Reserved concurrency (10) protects the Bedrock quota and cost.

## Alternatives considered
- **API Gateway REST API:** rich features (usage plans, WAF), but the default timeout is too short for synchronous runs.
- **Asynchronous (API Gateway → SQS → Lambda, or Step Functions):** the right design at higher volume or for longer runs; more moving parts than this stage needs.

## Consequences
- Simple, cheap, and secure by default (SigV4 signed requests only).
- No built-in throttling per client; acceptable for internal callers.
- Moving to an async job model later is a change at the edge only; the orchestrator stays the same.
