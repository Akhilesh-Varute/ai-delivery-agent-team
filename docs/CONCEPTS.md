# AI Concepts Implemented

A reference of every concept in this repo: what it is, why I used it, and where to find it.

| # | Concept | What it means here | Where |
|---|---|---|---|
| 1 | **Multi-agent orchestration** | A supervisor runs specialised agents and passes structured data between them | `orchestrator.py`, `agents/team.py` |
| 2 | **Agentic tool use (ReAct)** | The model reasons, calls a tool, reads the result and continues | `core/agent.py::run` |
| 3 | **Function calling via Bedrock Converse** | Tools are declared as `toolSpec` with a JSON schema; results return as `toolResult` | `core/agent.py::Tool.spec`, `llm/bedrock_client.py` |
| 4 | **Self-critique / reflection** | The reviewer critiques, and its feedback drives the next draft | `core/loop.py`, `orchestrator.py` |
| 5 | **LLM-as-judge** | A model scores output against criteria from 0 to 1 | `agents/team.py` (reviewer prompt) |
| 6 | **Loop control and break conditions** | `QUALITY_MET`, `STAGNATION`, `TOKEN_BUDGET`, `MAX_ITERATIONS` | `core/loop.py` |
| 7 | **Safety caps on agent loops** | `max_tool_steps`, `max_json_repairs`, `max_retries` | `core/agent.py`, `llm/resilient.py` |
| 8 | **Structured output and self-repair** | Tolerant JSON extraction; exact errors fed back to the model | `core/agent.py::run_json`, `core/guardrails.py` |
| 9 | **Grounding / hallucination check** | Code verifies every generated entity exists in the source data | `core/guardrails.py::check_grounding` |
| 10 | **PII redaction** | Emails, account IDs, access keys and IPs masked before inference | `core/guardrails.py::redact_records` |
| 11 | **Prompt-injection defence** | Instruction-like data flagged; data delimited and marked untrusted | `core/guardrails.py`, agent prompts |
| 12 | **Retry with exponential backoff and jitter** | Handles throttling without a thundering herd | `llm/resilient.py` |
| 13 | **Model routing** | Fast model for simple steps, strong model for reasoning | `agents/team.py::build_team` |
| 14 | **Prompt caching** | Bedrock `cachePoint` after the stable system prompt | `llm/bedrock_client.py` |
| 15 | **Context management / map-reduce** | Token-bounded chunks, summarised and then reduced | `core/context.py`, `orchestrator.py` |
| 16 | **Long-term memory** | Lessons saved, deduplicated, reinforced and injected into prompts | `core/memory.py` |
| 17 | **Token budgets** | Spend is a first-class stop condition | `core/loop.py`, `config.py` |
| 18 | **Observability** | Tokens, latency and estimated cost per agent and per run | `core/telemetry.py` |
| 19 | **Temperature control** | 0.0 for deterministic roles (planner, analyst, reviewer); 0.4 for generation | `agents/team.py` |
| 20 | **Provider abstraction** | Agents depend on one contract and message format, never on a vendor SDK | `llm/base.py`, `llm/__init__.py` |
| 21 | **Deterministic offline testing** | A mock that reproduces real failure modes | `llm/mock_client.py`, `tests/` |
| 22 | **Config-driven behaviour** | Every threshold and model ID is an env var | `config.py`, `.env.example` |
| 23 | **Evaluation harness and quality gate** | Golden cases plus deterministic scorers; CI fails below the gate | `evals/` |
| 24 | **Prompt versioning** | Prompts as semver files; every output records the versions used | `agent_team/prompts/` |
| 25 | **Amazon Bedrock Guardrails** | Managed prompt-attack filter and PII block/anonymise on every call | `llm/bedrock_client.py`, `infra/stack.py` |
| 26 | **Infrastructure as code** | One CDK stack for compute, safety, memory, IAM and monitoring | `infra/stack.py` |
| 27 | **Metrics via Embedded Metric Format** | One structured log line per run becomes CloudWatch metrics | `lambda_handler.py` |
| 28 | **Human feedback loop** | `/feedback` ratings per `run_id`; failures become eval cases | `lambda_handler.py`, `evals/cases/` |
| 29 | **Multi-provider adapters** | Bedrock, Anthropic API, and OpenAI-compatible endpoints (incl. local models) behind one interface | `llm/bedrock_client.py`, `llm/anthropic_client.py`, `llm/openai_client.py` |
| 30 | **Eval-driven model selection** | Candidates compared on the same cases for quality, cost and speed | `evals/compare.py` |

## Loop anatomy

```text
for n in 1..MAX_ITERATIONS:
    if tokens_used >= TOKEN_BUDGET:         break  TOKEN_BUDGET
    draft   = generator(feedback)           # inner loops: tool use + JSON repair
    verdict = reviewer(draft) + grounding
    keep best draft so far
    if verdict.score >= THRESHOLD:          break  QUALITY_MET
    if verdict.score - prev < MIN_IMPROVE:  break  STAGNATION
    feedback = verdict.feedback             # continue
else:                                              MAX_ITERATIONS
learn(verdict.lesson) -> playbook
```

## Continue vs. break: the rules I follow

- **Continue** only while there's a *specific* reason to expect improvement (actionable feedback, a tool result to read, a parser error to fix).
- **Break on success** as early as possible; extra iterations cost money and can make the output worse.
- **Break on no progress.** If the score isn't moving, another round is waste.
- **Break on budget.** Cost is a requirement, not an afterthought.
- **Always have a hard cap**, and fail loudly with a reason when you hit it.
