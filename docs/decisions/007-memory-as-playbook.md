# ADR-007: Long-term memory as a prompt playbook, not fine-tuning

**Status:** Accepted

## Context
The reviewer kept giving the same feedback, so every request paid for the same extra refinement round.

## Decision
Store short, general lessons in a playbook (from reviewer feedback that improved a draft, and from JSON repairs) and inject the top lessons into each agent's system prompt. In AWS the playbook lives in a versioned S3 object.

## Alternatives considered
- **Fine-tuning:** slow feedback cycle, needs a labelled dataset, ties the system to one model version.
- **Retrieving past runs with RAG:** useful for facts, but overkill for a handful of rules.

## Consequences
- Lessons take effect on the next run, with no training step.
- Lessons are human-readable and reviewable, and S3 versioning allows rollback.
- The playbook is capped per agent, and duplicate lessons are merged, so prompts stay small.
- A bad lesson could degrade output, which is why the eval suite runs cold (without memory) as a baseline and the quality alarm watches production.
