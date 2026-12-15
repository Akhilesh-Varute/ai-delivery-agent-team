# AI Delivery: Agent Team

**End-to-end delivery of a generative AI feature: a provider-agnostic, multi-agent system that turns a user's cloud data into new data, with evaluation, guardrails, model comparison, infrastructure as code, monitoring, and a memory that improves it every run.**

Runs offline (mock), on **Amazon Bedrock** (the production reference deployment), on the **Anthropic API**, or on any **OpenAI-compatible** endpoint, including local models through Ollama or vLLM.

> Built by **Akhilesh Varute** · Software Developer · AWS Certified Developer – Associate · AWS Certified AI Practitioner

| Start here | |
|---|---|
| 📖 [AI Delivery Story](docs/AI_DELIVERY_STORY.md) | The full lifecycle: Discover → Design → Build → Evaluate → Secure → Deploy → Operate → Improve |
| 🧭 [Decision log](docs/decisions/) | 9 ADRs: platform, models, agents, loops, guardrails, memory, evals, provider abstraction |
| 🧠 [Concepts](docs/CONCEPTS.md) | 30 AI engineering concepts, each mapped to the code |
| 🤝 [My dev AI team](ai-team/) | The specialised agents I build software with, their workflow and playbook |

---

## What this demonstrates

| Area | What's here | Where |
|---|---|---|
| **Agent architecture** | Five specialised agents, a supervisor, model routing | `agent_team/agents/`, `orchestrator.py` |
| **Agentic patterns** | Tool use (ReAct), self-critique, LLM-as-judge, self-repairing structured output | `agent_team/core/` |
| **Control flow** | Every loop has named break conditions; best result always kept | `core/loop.py`, `core/agent.py` |
| **Provider-agnostic models** | Bedrock, Anthropic API, OpenAI-compatible and mock adapters behind one interface | `agent_team/llm/` |
| **Evaluation** | Golden cases, deterministic scorers, CI gate, side-by-side model comparison | `evals/` |
| **Prompts as code** | Versioned prompt files, changelog, versions recorded in every output | `agent_team/prompts/` |
| **Safety** | PII redaction, injection defence, grounding checks, Bedrock Guardrails, least-privilege IAM | `core/guardrails.py`, `infra/` |
| **Resilience and cost** | Backoff with jitter, token budgets, prompt caching, map-reduce, per-agent cost tracking | `llm/resilient.py`, `core/` |
| **Deployment and operations** | AWS CDK stack, CloudWatch metrics (EMF), dashboard, alarms, run tracing | `infra/`, `lambda_handler.py` |
| **Continuous improvement** | Team playbook memory, user feedback endpoint, failures become eval cases | `core/memory.py`, `/feedback` |

---

## Demo in 60 seconds (no API keys needed)

```bash
pip install -r requirements.txt
python -m agent_team.cli --reset-memory        # run 1: the team starts with no lessons
python -m agent_team.cli                       # run 2: the team uses what it learned
python -m evals.run                            # quality gate over the golden cases
python -m evals.compare mock:strong mock:weak  # choose models with data
pytest -q                                      # 24 tests
```

**The team learns between runs:**

| | Run 1 (no memory) | Run 2 (with playbook) |
|---|---|---|
| Throttling recovered with backoff + jitter | yes | yes |
| PII values redacted before inference | 68 | 68 |
| Prompt injection detected in data | 1 | 1 |
| JSON repair turns | 2 | **0** |
| Generate ↔ review iterations | 2 | **1** |
| Total tokens | 11,941 | **5,850 (−51%)** |

**Models are chosen by evaluation, not by reputation:**

| Candidate | Checks passed | Avg quality | Est. cost | Gate |
|---|---|---|---|---|
| mock:strong | 100% | 0.97 | $0.102 | PASS |
| mock:weak | 90% | 0.76 | $0.020 | **FAIL**: recommendations missing evidence |

> Mock runs are deterministic, so they show the *mechanisms* reproducibly. Numbers from real providers will differ.

---

## Run with a real provider

```bash
# Amazon Bedrock (Claude Sonnet 4.6 + Haiku 4.5 via inference profiles)
PROVIDER=bedrock AWS_REGION=us-east-1 python -m agent_team.cli -v

# Anthropic API
PROVIDER=anthropic ANTHROPIC_API_KEY=... python -m agent_team.cli

# Any OpenAI-compatible endpoint, e.g. a local model with Ollama
PROVIDER=openai OPENAI_BASE_URL=http://localhost:11434/v1 PRIMARY_MODEL=llama3.1 python -m agent_team.cli

# Compare them on the same eval suite
python -m evals.compare bedrock anthropic openai:llama3.1
```

All settings are in [`.env.example`](.env.example).

## Architecture

```mermaid
flowchart LR
    D[(User cloud data)] --> G[Guardrails in code<br/>PII redaction · injection check]
    G --> S[Summarizer<br/>fast model · map]
    S --> P[Planner<br/>fast model]
    P --> A[Analyst<br/>primary model + tools]
    A --> GEN[Generator<br/>primary model]
    GEN --> R{Reviewer<br/>score + feedback}
    R -- "below threshold → feedback" --> GEN
    R -- "QUALITY_MET · STAGNATION ·<br/>TOKEN_BUDGET · MAX_ITERATIONS" --> V[Grounding check]
    V --> O[(Generated data + run_id)]
    R -. lessons .-> M[(Team playbook)]
    M -. injected into prompts .-> GEN
    S & P & A & GEN & R --> L[LLM interface]
    L --> B[Amazon Bedrock<br/>+ Guardrails]
    L --> AN[Anthropic API]
    L --> OA[OpenAI-compatible<br/>incl. local models]
    L --> MK[Mock]
```

## Loops and break conditions

| Loop | Continues when | Breaks when |
|---|---|---|
| Retry | provider throttles, overloads or times out | success, or `max_retries` |
| Tool use | model asks for a tool | model is done, or `max_tool_steps` |
| JSON repair | output fails validation | valid, or `max_json_repairs` |
| Refinement | score below threshold and still improving | `QUALITY_MET`, `STAGNATION`, `TOKEN_BUDGET`, `MAX_ITERATIONS` |
| Chunking | chunk has room | token limit reached |

## Reference deployment on AWS

```bash
cd infra && pip install -r requirements.txt
npx aws-cdk deploy -c alarmEmail=you@example.com
python ../scripts/invoke.py <FunctionUrl> ../examples/cloud_inventory.json
```

Lambda + Function URL (IAM auth), Amazon Bedrock Guardrail, S3 memory, least-privilege IAM, CloudWatch dashboard and alarms. Details in [`infra/README.md`](infra/README.md).

## Project layout

```
agent_team/
  llm/            one interface · Bedrock · Anthropic · OpenAI-compatible · mock · retry wrapper
  core/           agent (tool + JSON loops) · refine loop · guardrails · memory · context · telemetry
  prompts/        versioned prompt files + CHANGELOG
  agents/         team definition and model routing
  tools/          deterministic tools for the analyst
  orchestrator.py · cli.py · lambda_handler.py
evals/            golden cases · scorers · quality gate · model comparison
infra/            AWS CDK reference deployment
ai-team/          my development agent team, workflow and playbook
docs/             delivery story · concepts · decisions (ADRs)
examples/         synthetic cloud inventory (no real data)
scripts/          signed client for the deployed endpoint
tests/
```

## License

MIT © Akhilesh Varute
