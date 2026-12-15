# Architecture Decision Records

Short records of the significant decisions behind the AI layer: the context, the options considered, and the trade-offs accepted.

| ADR | Decision | Status |
|---|---|---|
| [001](001-amazon-bedrock.md) | Amazon Bedrock as the AI platform | Accepted |
| [002](002-model-selection-and-routing.md) | Claude Sonnet 4.6 as primary model, Haiku 4.5 for fast steps | Accepted |
| [003](003-multi-agent-team.md) | A team of specialised agents instead of one large prompt | Accepted |
| [004](004-explicit-loop-break-conditions.md) | Every loop has named break conditions | Accepted |
| [005](005-lambda-function-url.md) | Lambda Function URL instead of API Gateway | Accepted |
| [006](006-two-layers-of-guardrails.md) | In-code guardrails plus Amazon Bedrock Guardrails | Accepted |
| [007](007-memory-as-playbook.md) | Long-term memory as a prompt playbook, not fine-tuning | Accepted |
| [008](008-evaluation-gate.md) | Every prompt or model change must pass the eval suite | Accepted |
| [009](009-provider-agnostic-model-layer.md) | Provider-agnostic model layer; models chosen by evaluation | Accepted |
