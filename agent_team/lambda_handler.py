"""AWS Lambda entry point (behind a Lambda Function URL with IAM auth).

    POST /run       {"goal": "...", "records": [...]}       -> generated data
    POST /feedback  {"run_id": "...", "rating": 1-5, "comment": "..."}

Metrics are emitted in CloudWatch Embedded Metric Format (EMF): one structured
log line per run becomes CloudWatch metrics with no extra API calls.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

from .config import load_settings
from .core.guardrails import OutputError
from .llm import GuardrailBlocked
from .orchestrator import Orchestrator

NAMESPACE = "AIAgentTeam"
MAX_RECORDS = 5000


def _emf(metrics: dict[str, tuple[float, str]], props: dict[str, Any]) -> None:
    print(json.dumps({
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [{
                "Namespace": NAMESPACE,
                "Dimensions": [["Service"]],
                "Metrics": [{"Name": name, "Unit": unit} for name, (_, unit) in metrics.items()],
            }],
        },
        "Service": "agent-team",
        **{name: value for name, (value, _) in metrics.items()},
        **props,
    }))


def _response(status: int, body: dict[str, Any]) -> dict[str, Any]:
    return {"statusCode": status, "headers": {"content-type": "application/json"}, "body": json.dumps(body)}


def _run(body: dict[str, Any]) -> dict[str, Any]:
    records = body.get("records")
    if not isinstance(records, list) or not records:
        return _response(400, {"error": "records must be a non-empty list"})
    if len(records) > MAX_RECORDS:
        return _response(413, {"error": f"at most {MAX_RECORDS} records per request"})
    if not all(isinstance(r, dict) and "resource_id" in r for r in records):
        return _response(400, {"error": "every record needs a resource_id"})

    run_id = str(uuid.uuid4())
    started = time.perf_counter()
    orchestrator = Orchestrator(load_settings())
    try:
        result = orchestrator.run(records, body.get("goal", "Reduce monthly cloud cost."))
    except GuardrailBlocked as exc:
        _emf({"GuardrailBlocks": (1, "Count")}, {"run_id": run_id})
        return _response(422, {"run_id": run_id, "error": str(exc)})
    except OutputError as exc:
        _emf({"FailedRuns": (1, "Count")}, {"run_id": run_id, "error": str(exc)})
        return _response(502, {"run_id": run_id, "error": "the AI layer could not produce valid output"})

    latency_ms = (time.perf_counter() - started) * 1000
    _emf(
        {
            "Latency": (latency_ms, "Milliseconds"),
            "Tokens": (result.telemetry.total_tokens, "Count"),
            "EstimatedCostUSD": (result.telemetry.total_cost, "None"),
            "Iterations": (len(result.loop.iterations), "Count"),
            "QualityScore": (result.loop.best_score, "None"),
            "Retries": (getattr(orchestrator.llm, "retry_count", 0), "Count"),
            "PIIRedactions": (result.redactions, "Count"),
            "NewLessons": (len(result.new_lessons), "Count"),
        },
        {"run_id": run_id, "break_reason": result.loop.break_reason.value,
         "prompt_versions": result.generated.get("prompt_versions")},
    )
    return _response(200, {"run_id": run_id, **result.generated})


def _feedback(body: dict[str, Any]) -> dict[str, Any]:
    rating = body.get("rating")
    if not body.get("run_id") or not isinstance(rating, int) or not 1 <= rating <= 5:
        return _response(400, {"error": "run_id and rating (1-5) are required"})
    # User feedback becomes a metric and a searchable log line, closing the improve loop:
    # low ratings are reviewed, turned into eval cases, and fixed via prompts or the playbook.
    _emf({"UserRating": (rating, "None")}, {"run_id": body["run_id"], "comment": str(body.get("comment", ""))[:500]})
    return _response(202, {"status": "recorded"})


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    path = event.get("rawPath", "/run")
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _response(400, {"error": "body must be JSON"})
    if path.endswith("/feedback"):
        return _feedback(body)
    if path.endswith("/run") or path == "/":
        return _run(body)
    return _response(404, {"error": f"unknown path {path}"})
