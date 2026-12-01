"""Checkpoint 6: measure q11 without hub cut-off, preserving the main benchmark.

Run after benchmarking: python tools/budget.py hub-check
This may use one generator request and one judge request (both cached on reruns).
"""
from __future__ import annotations

import json

from kb import benchmark, config, graph_rag, llm


def main() -> None:
    q = next(q for q in benchmark.load_questions() if q["id"] == "q11")
    rows = [json.loads(line) for line in benchmark.RESULTS.read_text(encoding="utf-8").splitlines()]
    baseline = next(row for row in reversed(rows) if row["id"] == q["id"] and row["system"] == "graph")
    if baseline.get("error") or baseline.get("profile") != benchmark._profile():
        raise SystemExit("Run the graph benchmark with the same model profile first.")
    g = graph_rag.graph()
    seeds = graph_rag.seeds(q["question"], g)
    nodes, edges = graph_rag.expand(g, seeds)
    original = graph_rag.HUB_DEGREE
    llm.reset_usage()
    try:
        graph_rag.HUB_DEGREE = float("inf")
        out = graph_rag.answer(q["question"])
        verdict = benchmark.judge(q, out["answer"])
    finally:
        graph_rag.HUB_DEGREE = original
    usage = llm.reset_usage()
    evidence = {"id": q["id"], "profile": benchmark._profile(),
                "baseline": {"hub_degree": original, "nodes": len(nodes), "edges": len(edges),
                             "answer": baseline["answer"], "score": baseline["score"], "reason": baseline["reason"]},
                "without_hub_cutoff": {**out, "judge": verdict},
                "usage_including_judge": {"calls": usage.calls, "cached_calls": usage.cached_calls,
                                          "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
                                          "estimated_cost_usd": usage.cost_usd()}}
    path = config.OUT / "hub_cutoff_experiment.json"
    path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {path.name}: nodes {len(nodes)} -> {out['subgraph']['nodes']}; "
          f"scores {baseline['score']} -> {verdict['score']}; cache hits {usage.cached_calls}/{usage.calls}.")


if __name__ == "__main__":
    main()
