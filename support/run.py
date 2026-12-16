"""python -m support.run [--provider mock|bedrock|anthropic|openai]"""

from __future__ import annotations

import argparse

from .evaluate import evaluate, summarize
from .runners import BaselineRunner, OracleRunner


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="mock")
    args = ap.parse_args()

    print(summarize("oracle (hand-written, proves tests are satisfiable)", evaluate(OracleRunner())))
    if args.provider == "mock":
        from .naive_mock import NaiveSupportMock
        print("\n[mock] NOT a real measurement; a gullible stand-in to exercise the harness.")
        print(summarize("baseline_single_call [naive mock]", evaluate(BaselineRunner(NaiveSupportMock(), "naive-mock"))))
    else:
        import os
        os.environ["PROVIDER"] = args.provider
        from agent_team.config import load_settings
        from agent_team.llm import build_client
        cfg = load_settings()
        print(summarize(f"baseline_single_call [{args.provider}]",
                        evaluate(BaselineRunner(build_client(cfg), cfg.primary_model))))


if __name__ == "__main__":
    main()
