"""Measure retrieval: is the right document first, or in the top 3, for each ticket? The meaning
search alone and the hybrid search (ADR 0025) are scored side by side on the same vectors.

Run: make eval SUITE=retrieval   (every dataset; embedding calls only)
"""

import json
from statistics import mean
from typing import Any

from helpdesk.core.paths import EVAL_DIR
from helpdesk.domain.tickets import DATASETS, TICKETS_PATH, load_tickets
from helpdesk.evals.report import run_metadata
from helpdesk.evals.stats import wilson_interval
from helpdesk.retrieval.embeddings import EMBED_MODEL, embed, query_text
from helpdesk.retrieval.search import hybrid, nearest, open_synced_pool

EXPECTED_PATH = TICKETS_PATH.parent / "expected_docs.jsonl"
RESULTS_PATH = EVAL_DIR / "retrieval_results.json"
K = 3


def score_row(
    ticket_id: str, language: str, expected: str, ranked: list[tuple[float, str]]
) -> dict[str, Any]:
    """One ticket's result: the rank of the expected document's first chunk (None if not in the
    top K). `ranked` holds (cosine score, chunk id) pairs, best first."""
    docs = [chunk_id.split(".")[0] for _, chunk_id in ranked]
    rank = docs.index(expected) + 1 if expected in docs else None
    return {
        "id": ticket_id,
        "language": language,
        "expected": expected,
        "top_score": round(max(score for score, _ in ranked), 3),
        "top_chunks": [chunk_id for _, chunk_id in ranked],
        "rank": rank,
        "hit1": rank == 1,
        "hit3": rank is not None,
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """hit@1, hit@3 (with 95% intervals) and the mean reciprocal rank, over the tickets a document
    really answers. A set with none of them (the web set) gets no rates instead of a 0/0."""
    answerable = [r for r in rows if r["expected"] != "none"]
    unanswerable = [r for r in rows if r["expected"] == "none"]
    n = len(answerable)
    hits1, hits3 = sum(r["hit1"] for r in answerable), sum(r["hit3"] for r in answerable)
    scores = [r["top_score"] for r in answerable]
    none_scores = [r["top_score"] for r in unanswerable]
    return {
        "answerable": n,
        "hit@1": hits1 / n if n else None,
        "hit@1_ci": wilson_interval(hits1, n) if n else None,
        "hit@3": hits3 / n if n else None,
        "hit@3_ci": wilson_interval(hits3, n) if n else None,
        "mrr": mean(1 / r["rank"] if r["rank"] else 0.0 for r in answerable) if n else None,
        "top_score_answerable": [round(min(scores), 3), round(mean(scores), 3)] if n else None,
        "top_score_none": [round(mean(none_scores), 3), round(max(none_scores), 3)]
        if none_scores
        else None,
        "misses": [r["id"] for r in answerable if not r["hit3"]],
    }


def rate(value: float | None) -> str:
    return "-" if value is None else f"{value:.1%}"


def run() -> None:
    expected = {
        row["id"]: row["doc"]
        for row in map(json.loads, EXPECTED_PATH.read_text(encoding="utf-8").splitlines())
    }
    sets = {name: load_tickets(path) for name, path in DATASETS.items()}
    pool = open_synced_pool()  # the same search as production: SQL in Postgres
    all_tickets = [t for tickets in sets.values() for t in tickets]
    vectors = dict(
        zip(
            [t.id for t in all_tickets],
            embed([query_text(t.text) for t in all_tickets]),
            strict=True,
        )
    )

    datasets = {**DATASETS, "expected_docs": EXPECTED_PATH}
    results: dict[str, Any] = {"run": run_metadata("retrieval", EMBED_MODEL, datasets)}
    methods = ("vector", "hybrid")  # the same vectors, so only the search differs
    for name, tickets in sets.items():
        results[name] = {}
        for method in methods:
            rows = []
            for t in tickets:
                with pool.connection() as connection:
                    if method == "hybrid":
                        ranked = hybrid(connection, vectors[t.id], t.text, K, t.language)
                    else:
                        ranked = nearest(connection, vectors[t.id], K, t.language)
                scored = [(score, chunk.id) for score, chunk in ranked]
                rows.append(score_row(t.id, t.language, expected[t.id], scored))
            summary = summarize(rows)
            results[name][method] = {"summary": summary, "rows": rows}
            print(
                f"{name:9} {method:6}: {summary['answerable']:3} answerable | hit@1"
                f" {rate(summary['hit@1'])} | hit@3 {rate(summary['hit@3'])} | MRR"
                f" {rate(summary['mrr'])} | not in top {K}: {summary['misses'] or 'none'}"
            )
    RESULTS_PATH.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nSaved to {RESULTS_PATH.relative_to(RESULTS_PATH.parent.parent)}")
