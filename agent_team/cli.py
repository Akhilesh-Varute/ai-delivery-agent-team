"""Command line entry point.

    python -m agent_team.cli --data examples/cloud_inventory.json
    python -m agent_team.cli --reset-memory      # forget lessons, start fresh
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys

from .config import load_settings
from .orchestrator import Orchestrator

BAR = "=" * 78


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Bedrock AI agent team on cloud data.")
    parser.add_argument("--data", default="examples/cloud_inventory.json")
    parser.add_argument("--goal", default="Find concrete ways to cut this account's monthly cloud cost.")
    parser.add_argument("--out", default="output")
    parser.add_argument("--reset-memory", action="store_true", help="delete the team playbook first")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(message)s")
    settings = load_settings()

    if args.reset_memory and os.path.exists(settings.playbook_path):
        os.remove(settings.playbook_path)

    with open(args.data, encoding="utf-8") as fh:
        records = json.load(fh)

    print(BAR)
    print(f" AI Delivery Agent Team  |  provider: {settings.label}")
    print(f" primary model: {settings.primary_model}")
    print(f" fast model:    {settings.fast_model}")
    print(BAR)

    orchestrator = Orchestrator(settings)
    known_lessons = len(orchestrator.playbook.lessons)
    print(f" playbook: {known_lessons} lesson(s) loaded from previous runs\n")

    result = orchestrator.run(records, args.goal)

    print(" TRACE")
    for event in result.telemetry.events:
        print(f"  > {event}")
    retries = getattr(orchestrator.llm, "retry_count", 0)
    if retries:
        print(f"  > resilience: {retries} transient error(s) recovered with backoff + jitter")

    print(f"\n RESULT  break={result.loop.break_reason.value}  "
          f"iterations={len(result.loop.iterations)}  score={result.loop.best_score:.2f}")
    print(f" generated {len(result.generated['recommendations'])} recommendation(s), "
          f"est. savings ${result.generated['total_estimated_monthly_savings']:,.2f}/month\n")
    print(result.telemetry.table())

    os.makedirs(args.out, exist_ok=True)
    out_file = os.path.join(args.out, "recommendations.json")
    with open(out_file, "w", encoding="utf-8") as fh:
        json.dump(result.generated, fh, indent=2)
    with open(os.path.join(args.out, "plan.json"), "w", encoding="utf-8") as fh:
        json.dump(result.plan, fh, indent=2)
    print(f"\n wrote {out_file}")
    if result.new_lessons:
        print(f" team learned {len(result.new_lessons)} new lesson(s); run again to see fewer iterations.")
    print(BAR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
