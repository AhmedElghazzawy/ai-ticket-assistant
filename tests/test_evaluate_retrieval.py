"""Tests for the retrieval eval's summary: hand-made rows, no AI calls."""

from typing import Any

from helpdesk.evals.retrieval import score_row, summarize
from helpdesk.evals.stats import wilson_interval


def row(expected: str, rank: int | None, score: float = 0.8) -> dict[str, Any]:
    return {
        "id": expected,
        "expected": expected,
        "top_score": score,
        "rank": rank,
        "hit1": rank == 1,
        "hit3": rank is not None,
    }


ROWS = [
    row("sinavlar", rank=1),
    row("staj", rank=2),
    row("harc", rank=None),
    row("none", rank=None, score=0.5),  # no document answers it: not counted
]


def test_hit_rates_come_with_their_interval() -> None:
    summary = summarize(ROWS)
    assert summary["answerable"] == 3
    assert summary["hit@3"] == 2 / 3
    assert summary["hit@3_ci"] == wilson_interval(2, 3)
    assert summary["hit@1_ci"] == wilson_interval(1, 3)


def test_misses_and_unanswerable_scores_are_reported() -> None:
    summary = summarize(ROWS)
    assert summary["misses"] == ["harc"]
    assert summary["top_score_none"] == [0.5, 0.5]


def test_mean_reciprocal_rank_rewards_the_right_document_first() -> None:
    # 1/1 + 1/2 + 0 over the 3 answerable tickets: a document second counts half.
    assert summarize(ROWS)["mrr"] == (1 + 1 / 2 + 0) / 3


def test_a_set_without_answerable_tickets_has_no_rates() -> None:
    # The web set: no document answers any of it; 0/0 must not stop the whole run.
    summary = summarize([row("none", rank=None, score=0.5)])
    assert summary["answerable"] == 0
    assert summary["hit@1"] is None and summary["hit@3"] is None and summary["mrr"] is None
    assert summary["top_score_none"] == [0.5, 0.5]


def test_the_rank_is_the_first_chunk_of_the_expected_document() -> None:
    scored = score_row("t1", "tr", "staj", [(0.9, "sinavlar"), (0.8, "staj"), (0.7, "staj")])
    assert (scored["rank"], scored["hit1"], scored["hit3"]) == (2, False, True)
    assert scored["top_score"] == 0.9
