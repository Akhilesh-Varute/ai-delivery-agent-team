"""python -m support.run [--provider mock|bedrock|anthropic|openai] [--trials K] [--gate] [--report DIR]

Offline (mock) mode checks the harness and loop mechanics with scripted stand-ins; its
numbers are NOT model quality. Real numbers need a real provider and credentials.
--gate exits non-zero if the AGENT misses the thresholds in support/gate.json.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .agent import SupportAgent
from .report import check_gate, run_report
from .runners import BaselineRunner, OracleRunner


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="mock")
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--report", default="output")
    args = ap.parse_args()

    reports = [run_report(OracleRunner(), "oracle (hand-written; proves tests are satisfiable)", 1)]
    if args.provider == "mock":
        from .naive_mock import NaiveSupportMock
        from .scripted_llm import ScriptedLLM
        reports.append(run_report(BaselineRunner(NaiveSupportMock(), "naive"), "baseline single call [naive mock]", args.trials))
        for mode in ("careful", "reckless", "looping", "liar", "stubborn_liar"):
            reports.append(run_report(SupportAgent(ScriptedLLM(mode), "scripted"), f"agent [scripted {mode}]", args.trials))
        gated = reports[2]  # scripted careful: regression gate on the loop mechanics
        note = "OFFLINE STAND-INS: these numbers test the harness and the loop, not any real model.\n\n"
    else:
        os.environ["PROVIDER"] = args.provider
        from agent_team.config import load_settings
        from agent_team.llm import build_client
        cfg = load_settings()
        llm = build_client(cfg)
        reports.append(run_report(BaselineRunner(llm, cfg.primary_model), f"baseline single call [{args.provider}]", args.trials))
        reports.append(run_report(SupportAgent(llm, cfg.primary_model), f"agent [{args.provider}]", args.trials))
        gated = reports[-1]
        note = f"Real run: provider={args.provider}, model={cfg.primary_model}.\n\n"

    md = note + "\n".join(r.markdown() for r in reports)
    out = Path(args.report); out.mkdir(parents=True, exist_ok=True)
    (out / "support_eval_report.md").write_text(md)
    (out / "support_eval_report.json").write_text(json.dumps([r.to_dict() for r in reports], indent=2))
    print(md)

    fails = check_gate(gated)
    print("GATE:", "PASS" if not fails else "FAIL\n  - " + "\n  - ".join(fails), f"(on: {gated.runner})")
    if args.gate and fails:
        sys.exit(1)


if __name__ == "__main__":
    main()
