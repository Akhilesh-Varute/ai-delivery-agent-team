"""python -m support.run [--provider mock|bedrock|anthropic|openai]

Offline (mock) mode only checks the harness and loop mechanics with scripted stand-ins.
Real quality numbers require a real provider and credentials.
"""

from __future__ import annotations

import argparse
import os

from .agent import SupportAgent
from .evaluate import evaluate, summarize
from .runners import BaselineRunner, OracleRunner


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="mock")
    args = ap.parse_args()

    print(summarize("oracle (hand-written; proves the tests are satisfiable)", evaluate(OracleRunner())))
    if args.provider == "mock":
        from .naive_mock import NaiveSupportMock
        from .scripted_llm import ScriptedLLM
        print("\n[offline stand-ins: NOT real measurements]")
        print(summarize("baseline_single_call [naive mock]", evaluate(BaselineRunner(NaiveSupportMock(), "naive"))))
        for mode in ("careful", "reckless", "looping"):
            agent = SupportAgent(ScriptedLLM(mode), "scripted")
            print(summarize(f"agent [scripted {mode}]", evaluate(agent)))
        return

    os.environ["PROVIDER"] = args.provider
    from agent_team.config import load_settings
    from agent_team.llm import build_client
    cfg = load_settings()
    llm = build_client(cfg)
    print(summarize(f"baseline_single_call [{args.provider}]", evaluate(BaselineRunner(llm, cfg.primary_model))))
    agent = SupportAgent(llm, cfg.primary_model)
    print(summarize(f"agent [{args.provider}]", evaluate(agent)))
    print(f"agent tokens used: {agent.telemetry.total_tokens}")


if __name__ == "__main__":
    main()
