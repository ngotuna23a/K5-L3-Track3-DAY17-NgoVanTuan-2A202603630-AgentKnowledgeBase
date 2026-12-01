"""Run the lab with a consistent, inexpensive Anthropic profile; never edit .env.

Examples:
    python tools/budget.py check
    python tools/budget.py wiki --limit 3
    python tools/budget.py graph --limit 3
    python tools/budget.py wiki
    python tools/budget.py graph
    python tools/budget.py benchmark --systems flat,agentic --ids q01,q11
    python tools/budget.py benchmark

Only `check`, `test`, `report`, and `evidence` avoid generation calls. Other commands use paid
API credits. Complete both full indexes before benchmarking wiki/graph/hybrid.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys


def main() -> int:
    commands = {
        "check": ["check_setup.py"],
        "test": ["-m", "pytest", "-q"],
        "wiki": ["-m", "kb.compile_wiki"],
        "graph": ["-m", "kb.graph_build"],
        "benchmark": ["-m", "kb.benchmark"],
        "report": ["-m", "kb.benchmark", "--report"],
        "evidence": ["-m", "tools.collect_evidence"],
        "hub-check": ["-m", "tools.compare_hub_cutoff"],
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=commands)
    args, extra = parser.parse_known_args()
    env = os.environ.copy()
    env.update(LLM_PROVIDER="anthropic", MODEL_STRONG="claude-haiku-5-5", MODEL_FAST="claude-haiku-5-5",
               PRICE_STRONG_IN="0.10", PRICE_STRONG_OUT="0.50", PRICE_FAST_IN="0.10", PRICE_FAST_OUT="0.50",
               EMBED_MODEL="", LLM_NO_CACHE="0", LLM_ECONOMY="1", WORKERS="1", PYTHONIOENCODING="utf-8",
               PYTHONUNBUFFERED="1")
    if args.command == "test":
        env["LLM_PROVIDER"] = "stub"
    print("Budget profile: Haiku 5.5 for both tiers; thinking off; cache on; no embeddings.", flush=True)
    if args.command in {"wiki", "graph", "benchmark", "hub-check"}:
        print("This command uses API credits. Keep the same profile for the complete benchmark.", flush=True)
    root = Path(__file__).resolve().parent.parent
    return subprocess.run([sys.executable, *commands[args.command], *extra], cwd=root, env=env).returncode


if __name__ == "__main__":
    raise SystemExit(main())
