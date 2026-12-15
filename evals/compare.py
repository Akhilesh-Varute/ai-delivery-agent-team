"""Compare model providers and models on the same golden eval suite.

Choosing a model is an engineering decision, so it is made with data:
the same cases, the same checks, side by side on quality, cost and speed.

    python -m evals.compare mock:strong mock:weak          # offline demo
    python -m evals.compare bedrock anthropic              # default models per provider
    python -m evals.compare anthropic:claude-sonnet-4-6:claude-haiku-4-5 \\
                            openai:gpt-model-name  openai:llama3.1           # with OPENAI_BASE_URL

Spec format: provider[:primary_model[:fast_model]]. For mock, the second part
is the profile ("strong" or "weak").
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import replace
from pathlib import Path

from agent_team.config import DEFAULT_MODELS, load_settings

from .run import load_cases, run_suite


def settings_for(spec: str, base):
    provider, *rest = spec.split(":")
    if provider == "mock":
        profile = rest[0] if rest else "strong"
        primary = "mock-weak" if profile == "weak" else "mock-strong"
        return replace(base, provider="mock", mock_profile=profile, primary_model=primary, fast_model="mock-fast")
    default_primary, default_fast = DEFAULT_MODELS[provider]
    primary = rest[0] if rest else default_primary
    fast = rest[1] if len(rest) > 1 else (default_fast or primary)
    if not primary:
        raise SystemExit(f"{spec}: give a model name, e.g. {provider}:<model>")
    return replace(base, provider=provider, primary_model=primary, fast_model=fast)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare providers/models on the eval suite.")
    parser.add_argument("specs", nargs="+", help="provider[:primary_model[:fast_model]]")
    parser.add_argument("--min-pass-rate", type=float, default=float(os.getenv("EVAL_MIN_PASS_RATE", "1.0")))
    parser.add_argument("--min-quality", type=float, default=float(os.getenv("EVAL_MIN_QUALITY", "0.85")))
    parser.add_argument("--out", default="output")
    args = parser.parse_args(argv)

    base, cases = load_settings(), load_cases(None)
    lines = [
        "# Model comparison",
        "",
        f"Same {len(cases)} golden cases and checks for every candidate. Gate: pass rate ≥ {args.min_pass_rate:.0%}, "
        f"avg quality ≥ {args.min_quality:.2f}.",
        "",
        "| candidate | primary / fast model | checks passed | avg quality | avg iterations | tokens | est. cost $ | gate |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for spec in args.specs:
        settings = settings_for(spec, base)
        summary = run_suite(settings, cases)
        rows = summary["cases"]
        gate = summary["pass_rate"] >= args.min_pass_rate and summary["avg_quality"] >= args.min_quality
        lines.append(
            f"| {spec} | `{settings.primary_model}` / `{settings.fast_model}` | {summary['pass_rate']:.0%} | "
            f"{summary['avg_quality']:.2f} | {sum(r['iterations'] for r in rows) / len(rows):.1f} | "
            f"{sum(r['tokens'] for r in rows):,} | {sum(r['est_cost_usd'] for r in rows):.4f} | "
            f"{'PASS' if gate else 'FAIL'} |"
        )
        failed = sorted({f"{r['case']}.{c['name']}" for r in rows for c in r["checks"] if not c["passed"]})
        if failed:
            lines.append(f"| ↳ failed checks | {', '.join(failed)} | | | | | | |")

    report = "\n".join(lines)
    print(report)
    os.makedirs(args.out, exist_ok=True)
    Path(args.out, "model_comparison.md").write_text(report + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
