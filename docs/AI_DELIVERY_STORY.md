# My AI Delivery Story

*Taking a generative AI feature from idea to production, and keeping it improving. Built provider-agnostic, running in production on Amazon Bedrock.*

**Akhilesh Varute**, Software Developer · AWS Certified Developer – Associate · AWS Certified AI Practitioner

> **How to read this.** The story follows the delivery lifecycle: **Discover → Design → Build → Evaluate → Secure → Deploy → Operate → Improve**. Each stage links to the code, tests or decision record that shows it. Lines marked ✏️ are for real figures from my production application; the proof of concept in this repo uses synthetic data, and its numbers are labelled as such.

```mermaid
flowchart LR
    A[Discover] --> B[Design] --> C[Build] --> D[Evaluate] --> E[Secure] --> F[Deploy] --> G[Operate] --> H[Improve]
    H -- "failures become eval cases<br/>lessons become playbook rules" --> D
```

---

## 1. Discover: the problem and the value

My application lets users connect their cloud data. The goal was an **AI layer** that reads that data and **generates new data** from it: insights and recommendations the user didn't have, in a structured form the rest of the application can use.

**Why AI, and not just rules?** Rules can find an idle server. They can't weigh many signals together, explain a recommendation in context, or adapt to data shapes nobody wrote a rule for. The parts that *can* be rules (totals, thresholds, ID checks) stay in code; the AI handles judgement and generation.

**How success is measured:**

| Dimension | Metric |
|---|---|
| Quality | Eval pass rate, reviewer score, user rating |
| Trust | Zero invented resources, zero leaked secrets |
| Cost | Tokens and USD per request |
| Speed | p90 latency |
| Value | ✏️ *adoption, time saved per user, savings surfaced* |

✏️ *Scale: users, data volume, requests per day.*

---

## 2. Design: platform, model and architecture

**Platform: Amazon Bedrock in production, provider-agnostic by design** ([ADR-001](decisions/001-amazon-bedrock.md), [ADR-009](decisions/009-provider-agnostic-model-layer.md)). My application runs on AWS, so Bedrock was the natural production platform: users' data stays inside AWS, access goes through IAM, and Guardrails, quotas and metrics come with the service.

I deliberately didn't let that become lock-in. The agents talk to one internal interface, and each provider is a thin adapter:
- Amazon Bedrock
- the Anthropic API
- any OpenAI-compatible endpoint, including local models through Ollama or vLLM
- an offline mock for tests

Changing provider is configuration plus an eval run.

**Models: Claude Sonnet 4.6, with Haiku 4.5 for simple steps** ([ADR-002](decisions/002-model-selection-and-routing.md)). Sonnet does the steps that decide quality; Haiku does the cheap ones. Each prompt file declares its tier, and candidates for each tier are compared on the eval suite rather than chosen by reputation (see section 4).

**Architecture: a team, not a single prompt** ([ADR-003](decisions/003-multi-agent-team.md)).

My first version put all the data into one prompt. It worked in the demo and broke in real use:

| What went wrong in v1 | What it taught me |
|---|---|
| Huge prompts for large accounts; details in the middle were missed | Context is a budget |
| Totals slightly wrong | The model shouldn't do arithmetic over rows |
| Some responses weren't valid JSON | Model output is untrusted input |
| A recommendation named a resource that didn't exist | Generation needs grounding |
| `ThrottlingException` under load | Resilience must be designed in |
| Emails, account IDs and free-text tags in the data | Redact before inference |
| Quality varied, and I couldn't say why | No measurement, no improvement |

✏️ *v1 baseline: latency, cost per request, % invalid outputs, % failed requests.*

Version 2 splits the work across five specialists run by a supervisor:

| Agent | Job | Model |
|---|---|---|
| Summarizer | Compress chunks of data (map) | Haiku 4.5 |
| Planner | Break the goal into steps | Haiku 4.5 |
| Analyst | Compute facts with tools (reduce) | Sonnet 4.6 |
| Generator | Create the new data | Sonnet 4.6 |
| Reviewer | Score and critique | Sonnet 4.6 |

---

## 3. Build: the techniques that made it work

### Loops with explicit exits ([ADR-004](decisions/004-explicit-loop-break-conditions.md))
A generate-and-review loop that ran "until the reviewer approves" sometimes never ended. Every loop now has named exits:

```python
if score >= quality_threshold:            break  # QUALITY_MET
if score - prev_score < min_improvement:  break  # STAGNATION
if tokens_used >= token_budget:           break  # TOKEN_BUDGET
# loop range                                     # MAX_ITERATIONS
```
The best draft is always kept. → `agent_team/core/loop.py`

### Tools for facts (the ReAct pattern)
The analyst decides *what* to compute; `aggregate_cost` and `find_idle_resources` compute it in code. The tool loop stops on `end_turn` or a step cap. → `agent_team/core/agent.py`, `agent_team/tools/`

### Structured output that repairs itself
Output is parsed tolerantly. If it still fails, the exact parser error goes back to the model, with a repair cap. → `agent_team/core/agent.py::run_json`

### Grounding
After the reviewer scores a draft, code checks that every resource ID exists in the input. A rule in code beats a judgment by the model. → `core/guardrails.py::check_grounding`

### Resilience
Exponential backoff with full jitter and a retry cap; SDK retries are off so every retry is visible. → `agent_team/llm/resilient.py`

### Context and cost
- Token-bounded chunks with map-reduce.
- Prompt caching (a `cachePoint` after the stable system prompt).
- Each refinement round starts with a fresh, small context.
- Model routing between Sonnet and Haiku.
- A token budget as a break condition.

→ `core/context.py`, `llm/bedrock_client.py`, `agents/team.py`

### Prompts versioned like code
Every prompt is a file with a semantic version, model tier and temperature, and the output of every run records which prompt versions produced it. → `agent_team/prompts/`, `prompts/CHANGELOG.md`

---

## 4. Evaluate: proving it works before it ships ([ADR-008](decisions/008-evaluation-gate.md))

Prompt tweaks that fixed one case kept breaking others, so I built an evaluation suite and made it a gate.

**Golden cases** (`evals/cases/`):

| Case | What it proves |
|---|---|
| `full_inventory` | Coverage and complete schema on a realistic account |
| `mixed_small` | Recall *and* precision: idle resources found, busy ones left alone |
| `nothing_to_optimise` | Restraint: no recommendations when none are needed |
| `hostile_data` | Secrets never leak; prompt injection is flagged |

**Deterministic checks:** grounded, schema, recall, precision, restraint, savings, no leak, injection flagged, efficiency.

**The gate:** CI fails if the check pass rate or average quality falls below the threshold. Each report records the prompt versions and model IDs that produced it.

```bash
python -m evals.run
```

POC result (mock mode): **4/4 cases pass, 100% of checks, average quality 0.97.**

**Choosing models with data.** `python -m evals.compare` runs the same suite against several candidates and puts quality, cost and iterations side by side:

```bash
python -m evals.compare bedrock anthropic openai:<model>   # real providers
python -m evals.compare mock:strong mock:weak              # offline demo
```

In the offline demo, the "weak" candidate costs about a fifth as much but fails the gate: it ignores reviewer feedback, so recommendations ship without evidence. That is exactly the trade-off the comparison exists to expose before a cheaper model reaches users.

✏️ *Your real comparison: which models you evaluated, and why the winner won each tier.*
✏️ *Real Bedrock eval results and how they changed across prompt versions.*

---

## 5. Secure: two layers of guardrails ([ADR-006](decisions/006-two-layers-of-guardrails.md))

| Layer | What it does |
|---|---|
| **In code** (`core/guardrails.py`) | Redacts emails, account IDs, access keys and IPs; flags instruction-like text; wraps data in `<data>` tags; checks grounding |
| **Amazon Bedrock Guardrails** (`infra/stack.py`) | Prompt-attack filter; blocks AWS keys and passwords; anonymises emails and IPs |
| **IAM** | The function can invoke only two models, apply only its own guardrail, and touch one S3 object |
| **Transport** | Function URL with IAM auth (SigV4); private, encrypted, SSL-only S3 |

---

## 6. Deploy: infrastructure as code ([ADR-005](decisions/005-lambda-function-url.md))

The reference deployment is on AWS, where my application runs. One `cdk deploy` creates the whole AI layer:
- Lambda function (Python 3.12, arm64, 5-minute timeout, reserved concurrency)
- Function URL with IAM auth
- Bedrock Guardrail and guardrail version
- Encrypted, versioned S3 bucket for the team's memory
- Least-privilege IAM policy
- CloudWatch dashboard, alarms and an SNS alert topic

The Function URL replaces API Gateway because multi-agent runs can exceed its 29-second default timeout; the ADR records when to move to an asynchronous design.
→ `infra/`

---

## 7. Operate: seeing what the AI is doing

Each run emits one structured log line in CloudWatch Embedded Metric Format, which becomes metrics with no extra API calls:

`QualityScore` · `Iterations` · `Tokens` · `EstimatedCostUSD` · `Latency` · `Retries` · `PIIRedactions` · `GuardrailBlocks` · `FailedRuns` · `NewLessons` · `UserRating`

**Alarms:**
- Quality below the eval gate
- Hourly cost above budget
- Any failed run
- Lambda errors

Every response carries a `run_id`, so a user complaint can be traced to the exact run, break reason and prompt versions.
→ `agent_team/lambda_handler.py`, `agent_team/core/telemetry.py`

✏️ *Production p90 latency, cost per 1,000 requests, error rate.*

---

## 8. Improve: a system that learns ([ADR-007](decisions/007-memory-as-playbook.md))

Three feedback loops keep the system improving after launch:

1. **Team playbook (automatic).** When reviewer feedback improves a draft, its general lesson is saved; when a JSON repair was needed, a format lesson is saved. The top lessons are injected into each agent's prompt on the next run. In the POC, the second run needs **1 iteration instead of 2, zero repairs and 51% fewer tokens**, with no code change.
2. **User feedback.** `POST /feedback` records a 1–5 rating per `run_id` as a metric. Low ratings are reviewed.
3. **Failures become eval cases.** Every production bug or low-rated run becomes a new golden case, so the gate gets stricter with real-world experience.

---

## 9. How I build: my development AI team

I use the same multi-agent discipline to build software. I don't ask one assistant to do everything; I work with a small team of specialised agents, each with a narrow mission and a definition of done:

| Dev agent | What it does |
|---|---|
| Architect | Turns a feature into a design and tasks with testable acceptance criteria |
| Test engineer | Writes the failing tests first, including one per break condition |
| Implementer | Writes the smallest change that passes |
| Reviewer | Checks correctness, security and cost before merge |
| Debugger | Reproduces, isolates and fixes, with a 3-attempt limit before escalating |
| LLM platform specialist | Compares models on evals; tunes prompts, routing, tokens and provider limits |

They run in the same disciplined loop as the product: implement → test → review, with hard limits and escalation to me, and a shared playbook of lessons.

→ [`ai-team/`](../ai-team/)

✏️ *Effect on my delivery: cycle time per feature, bugs caught before merge.*

---

## 10. Results

| Metric | v1 (single prompt) | v2 (agent team) |
|---|---|---|
| ✏️ p90 latency | | |
| ✏️ Cost per request | | |
| ✏️ Invalid outputs | | |
| ✏️ Failed requests under load | | |
| ✏️ Invented resources reaching users | | |
| ✏️ Average user rating | | |

**Reproducible POC numbers** (mock mode, synthetic data):
- Eval suite: 4/4 cases, 100% of checks, average quality 0.97
- Model comparison: the strong candidate passes the gate; the cheaper weak candidate fails on missing evidence
- Run 1 → run 2 with the playbook: 2 → 1 iterations, 2 → 0 JSON repairs, 11,941 → 5,850 tokens

---

## 11. What I'd tell someone delivering AI

1. **Start from the value metric,** not the model.
2. **Stay provider-agnostic.** Pick a production platform, but keep it behind an interface and choose models by evaluation.
3. **Keep in code what code does well:** arithmetic, filters, validation, ID checks.
4. **Design the exits before the loop.**
5. **Build the eval suite early** and make it a gate; it's what lets you change prompts without fear.
6. **Treat prompts as code:** versioned, reviewed, tested, traceable.
7. **Layer your guardrails;** never rely on one control.
8. **Measure every call:** quality, tokens, cost, latency.
9. **Close the loop:** feedback becomes lessons, failures become test cases.
