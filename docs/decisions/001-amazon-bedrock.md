# ADR-001: Amazon Bedrock as the production AI platform

**Status:** Accepted

## Context
The application reads users' cloud data and generates new data from it. That data is sensitive, the rest of the system already runs on AWS, and the model landscape changes every few months.

## Decision
Use Amazon Bedrock and its Converse API as the only path to foundation models.

## Alternatives considered
- **A model provider's API directly:** fastest access to new features, but data leaves the AWS boundary and needs separate credentials, billing and monitoring.
- **Self-hosting an open model (SageMaker or EC2 GPUs):** full control, but high fixed cost and an operational burden that isn't justified at this stage.

## Consequences
- Data stays in AWS; access is controlled by IAM, and calls are logged by CloudTrail.
- One request format across models, so switching or routing models is a config change.
- Managed Guardrails, quotas and CloudWatch metrics are available out of the box.
- New model features can arrive on Bedrock later than on the provider's own API.
- Throttling quotas must be designed for (see ADR-004 and the retry wrapper).
- Bedrock is a deployment choice, not a lock-in: the agents talk to a provider-neutral layer (ADR-009).
