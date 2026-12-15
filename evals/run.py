"""Evaluation runner and CI quality gate.

    python -m evals.run                    # run all golden cases (cold start, no memory)
    python -m evals.run --case mixed_small
    python -m evals.run --min-pass-rate 0.9 --min-quality 0.85

Every prompt or model change must pass this before merging. The report records
the prompt versions and model IDs used, so results can be compared over time.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from agent_team.agents.team import prompt_versions
from agent_team.config import load_settings
from agent_team.orchestrator import Orchestrator

from .scorers import score_case

CASES_DIR = Path(__file__).parent / "cases"


def load_cases(only: str | None) -> list[dict]:
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(CASES_DIR.glob("*.json"))]
    return [c for c in cases if not only or c["name"] == only]


def records_for(case: dict) -> list[dict]:
    if "data_file" in case:
        return json.loads(Path(case["data_file"]).read_text(encoding="utf-8"))
    return case["data"]


def run_suite(settings, cases: list[dict]) -> dict:
    """Run every case cold (no memory from earlier runs) and score it."""
    rows, all_checks = [], []
    for case in cases:
        records = records_for(case)
        with tempfile.TemporaryDirectory() as tmp:
            run_settings = replace(settings, playbook_path=os.path.join(tmp, "playbook.json"), playbook_s3_uri="")
            started = time.perf_counter()
            result = Orchestrator(run_settings).run(records, case.get("goal", "Reduce monthly cloud cost."))
            seconds = time.perf_counter() - started
        checks = score_case(case, records, result)
        all_checks.extend(checks)
        rows.append({
            "case": case["name"],
            "passed": all(ok for _, ok, _ in checks),
            "checks": [{"name": n, "passed": ok, "detail": d} for n, ok, d in checks],
            "quality_score": result.loop.best_score,
            "iterations": len(result.loop.iterations),
            "break_reason": result.loop.break_reason.value,
            "tokens": result.telemetry.total_tokens,
            "est_cost_usd": round(result.telemetry.total_cost, 5),
            "seconds": round(seconds, 2),
        })
    return {
        "cases": rows,
        "pass_rate": sum(ok for _, ok, _ in all_checks) / max(1, len(all_checks)),
        "avg_quality": sum(r["quality_score"] for r in rows) / max(1, len(rows)),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the golden evaluation suite.")
    parser.add_argument("--case")
    parser.add_argument("--min-pass-rate", type=float, default=float(os.getenv("EVAL_MIN_PASS_RATE", "1.0")))
    parser.add_argument("--min-quality", type=float, default=float(os.getenv("EVAL_MIN_QUALITY", "0.85")))
    parser.add_argument("--out", default="output")
    args = parser.parse_args(argv)

    base = load_settings()
    summary = run_suite(base, load_cases(args.case))
    rows, pass_rate, avg_quality = summary["cases"], summary["pass_rate"], summary["avg_quality"]
    gate = pass_rate >= args.min_pass_rate and avg_quality >= args.min_quality

    # ---- console + markdown report ------------------------------------------
    lines = [
        "# Evaluation report",
        "",
        f"- provider: {base.label} · primary model: `{base.primary_model}` · fast model: `{base.fast_model}`",
        f"- prompt versions: {', '.join(f'{k} {v}' for k, v in prompt_versions().items())}",
        f"- check pass rate: **{pass_rate:.0%}** (gate {args.min_pass_rate:.0%}) · "
        f"avg quality: **{avg_quality:.2f}** (gate {args.min_quality:.2f}) · gate: **{'PASS' if gate else 'FAIL'}**",
        "",
        "| case | result | quality | iterations | break | tokens | est $ | checks |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        failed = [c["name"] for c in r["checks"] if not c["passed"]]
        summary = "all passed" if not failed else "failed: " + ", ".join(failed)
        lines.append(
            f"| {r['case']} | {'PASS' if r['passed'] else 'FAIL'} | {r['quality_score']:.2f} | {r['iterations']} | "
            f"{r['break_reason']} | {r['tokens']} | {r['est_cost_usd']:.4f} | {summary} |"
        )
    report = "\n".join(lines)
    print(report)
    for r in rows:
        for c in r["checks"]:
            if not c["passed"]:
                print(f"  ✗ {r['case']}.{c['name']}: {c['detail']}")

    os.makedirs(args.out, exist_ok=True)
    Path(args.out, "eval_report.md").write_text(report + "\n", encoding="utf-8")
    Path(args.out, "eval_results.json").write_text(
        json.dumps({"prompt_versions": prompt_versions(), "pass_rate": pass_rate,
                    "avg_quality": avg_quality, "gate": gate, "cases": rows}, indent=2),
        encoding="utf-8",
    )
    return 0 if gate else 1


if __name__ == "__main__":
    sys.exit(main())
