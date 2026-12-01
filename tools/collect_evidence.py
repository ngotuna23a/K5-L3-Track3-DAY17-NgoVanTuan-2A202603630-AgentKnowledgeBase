"""Collect measurements for the learner's report; cached LLM responses only.

Run after the complete benchmark: python tools/budget.py evidence
Writes out/lab_evidence.json. It contains measurements, not report analysis.
"""
from __future__ import annotations

from collections import Counter
import json
import os

import numpy as np

os.environ["LLM_CACHE_ONLY"] = "1"

from kb import agentic_rag, benchmark, config, graph_build, graph_rag
from kb.chunking import build_chunks
from kb.compile_wiki import find_near_duplicates, shingles
from kb.crawl import load_pages
from kb.retriever import get_retriever


def main() -> None:
    pages, questions = load_pages(), benchmark.load_questions()
    rows = [json.loads(line) for line in benchmark.RESULTS.read_text(encoding="utf-8").splitlines()]
    latest = {(row["system"], row["id"]): row for row in rows}
    systems = list(benchmark._systems())
    expected = {(system, q["id"]) for system in systems for q in questions}
    if expected - latest.keys() or any(latest[key]["error"] for key in expected):
        raise SystemExit("Complete the 6 x 25 benchmark without errors before collecting evidence.")
    shortest, longest = (pick(pages, key=lambda p: len(p["markdown"])) for pick in (min, max))
    duplicates = find_near_duplicates(pages)
    shingle_sets = {page["slug"]: shingles(page["markdown"]) for page in pages}
    duplicate_pairs = []
    for i, a in enumerate(pages):
        for b in pages[i + 1:]:
            if a["section"] == b["section"]:
                continue
            sa, sb = shingle_sets[a["slug"]], shingle_sets[b["slug"]]
            union = sa | sb
            similarity = len(sa & sb) / len(union) if union else 0
            if similarity >= 0.5:
                duplicate_pairs.append({"a": a["slug"], "b": b["slug"], "jaccard": similarity})
    comparison, sizes = [], {}
    for strategy in ("fixed", "heading"):
        lengths = [len(chunk["text"]) for chunk in build_chunks(strategy)]
        sizes[strategy] = {"chunks": len(lengths), "median_chars": float(np.median(lengths)), "max_chars": max(lengths)}
    for q in questions:
        record = {"id": q["id"], "gold_pages": q["gold_pages"]}
        for strategy in ("fixed", "heading"):
            hits = get_retriever(strategy).search(q["question"], 6)
            slugs = list(dict.fromkeys(hit["slug"] for hit in hits))
            record[strategy] = {"pages": slugs, "recall": benchmark.page_recall(slugs, q["gold_pages"])}
        comparison.append(record)

    g = graph_build.load()
    node_types = Counter(data["type"] for _, data in g.nodes(data=True))
    edge_layers = Counter(data["layer"] for *_, data in g.edges(data=True))
    relations = Counter(data["relation"] for *_, data in g.edges(data=True))
    raw_validation = json.loads((config.OUT / "triple_validation.json").read_text(encoding="utf-8"))
    validation = Counter()
    for counts in raw_validation.values():
        validation.update(counts)

    pdf_question = next(q for q in questions if q["id"] == "q11")
    start = graph_rag.seeds(pdf_question["question"], g)
    nodes, edges = graph_rag.expand(g, start)
    _, cited = graph_rag.textualize(g, pdf_question["question"], nodes, edges)
    saved_limit = graph_rag.HUB_DEGREE
    try:
        graph_rag.HUB_DEGREE = float("inf")
        all_nodes, all_edges = graph_rag.expand(g, start)
    finally:
        graph_rag.HUB_DEGREE = saved_limit

    traces, cache_misses = {}, []
    for q in questions:
        try:
            out = agentic_rag.answer(q["question"])
            traces[q["id"]] = {key: out[key] for key in ("steps", "sufficient", "trace", "stop_reason", "pages")}
        except RuntimeError as error:
            cache_misses.append({"id": q["id"], "reason": str(error)})

    rng = np.random.default_rng(42)
    samples = rng.integers(0, len(questions), size=(1000, len(questions)))
    flat = np.array([latest[("flat", q["id"])]["score"] for q in questions])
    confidence = {}
    for system in systems:
        if system == "flat":
            continue
        delta = np.array([latest[(system, q["id"])]["score"] for q in questions]) - flat
        interval = np.quantile(delta[samples].mean(axis=1), [0.025, 0.975]) * 100
        confidence[system] = {"accuracy_delta_pp": float(delta.mean() * 100), "ci95_pp": interval.tolist()}

    index_costs = json.loads((config.OUT / "index_costs.json").read_text(encoding="utf-8"))
    avg_cost = {system: float(np.mean([latest[(system, q["id"])]["cost_usd"] for q in questions]))
                for system in systems}
    break_even = {}
    for system in ("wiki", "graph"):
        saving = avg_cost["flat"] - avg_cost[system]
        break_even[system] = {"index_cost_usd": index_costs[system]["cost_usd"],
                              "saving_per_question_usd": saving,
                              "questions": index_costs[system]["cost_usd"] / saving if saving > 0 else None}
    manual_review = []
    for kind in sorted({q["type"] for q in questions}):
        q = next(q for q in questions if q["type"] == kind)
        manual_review.append({"id": q["id"], "type": kind, "question": q["question"], "reference": q["expected"],
                              "systems": {system: {key: latest[(system, q["id"])][key]
                                                   for key in ("answer", "score", "reason")}
                                          for system in systems}})

    evidence = {
        "models": {"provider": config.LLM_PROVIDER, "strong": config.MODEL_STRONG, "fast": config.MODEL_FAST,
                   "economy": os.getenv("LLM_ECONOMY") == "1"},
        "corpus": {"sections": dict(Counter(p["section"] for p in pages)),
                   "page_metadata_fields": sorted(pages[0]),
                   "question_types": dict(Counter(q["type"] for q in questions)),
                   "shortest": {"slug": shortest["slug"], "chars": len(shortest["markdown"])},
                   "longest": {"slug": longest["slug"], "chars": len(longest["markdown"])},
                   "top_symbols": Counter(s for p in pages for s in set(p["symbols"])).most_common(15),
                   "duplicate_pages": duplicates, "duplicate_pairs": duplicate_pairs},
        "chunk_sizes": sizes, "chunk_comparison": comparison,
        "graph": {"nodes": len(g), "edges": g.number_of_edges(), "node_types": dict(node_types),
                  "edge_layers": dict(edge_layers), "relations": dict(relations), "triple_validation": dict(validation)},
        "q11_graph": {"seeds": start, "nodes": len(nodes), "edges": len(edges), "cited_pages": cited,
                      "reached_pages": sorted(n[5:] for n in nodes if n.startswith("page:")),
                      "without_hub_cutoff": {"nodes": len(all_nodes), "edges": len(all_edges)}},
        "agentic_traces": traces, "trace_cache_misses": cache_misses,
        "paired_bootstrap_vs_flat": {"resamples": 1000, "seed": 42, "results": confidence},
        "wiki_conflicts": (config.WIKI_DIR / "_lint.md").read_text(encoding="utf-8"),
        "index_costs": index_costs, "break_even_vs_flat": break_even, "manual_review_candidates": manual_review,
    }
    destination = config.OUT / "lab_evidence.json"
    experiment = config.OUT / "hub_cutoff_experiment.json"
    if experiment.exists():
        evidence["hub_cutoff_experiment"] = json.loads(experiment.read_text(encoding="utf-8"))
    destination.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {destination.name}: corpus, retrieval, graph, traces and bootstrap measurements.")
    print(f"Agentic traces: {len(traces)}; cache misses: {len(cache_misses)}; no paid calls allowed.")


if __name__ == "__main__":
    main()
