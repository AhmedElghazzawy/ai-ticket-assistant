"""Tests for the model comparison: hand-made result files and the real saved ones. No model calls."""

import json
from pathlib import Path
from typing import Any

import pytest

from helpdesk.core.paths import EVAL_DIR
from helpdesk.domain.tickets import TICKETS_PATH, Ticket, load_tickets
from helpdesk.evals import compare

PROMPT, DATASET = "prompt-now", "tickets-now"


def ticket(tid: str, escalate: bool = False) -> Ticket:
    return Ticket(
        id=tid,
        text="SECRET TICKET TEXT",
        language="en",
        category="billing",
        priority="medium",
        escalate=escalate,
    )


TICKETS = [ticket("a"), ticket("b"), ticket("c", escalate=True), ticket("d", escalate=True)]


def labels(escalate: bool = False, category: str = "billing") -> dict[str, Any]:
    return {
        "reason": "SECRET REASON",
        "category": category,
        "priority": "medium",
        "escalate": escalate,
    }


def save_classifier(
    folder: Path,
    name: str,
    predictions: dict[str, Any],
    prompt: str = PROMPT,
    dataset: str = DATASET,
    asked: list[str] | None = None,
    **changes: Any,
) -> None:
    saved: dict[str, Any] = {
        "run": {"prompts": {"classifier": prompt}, "datasets": {"dev": dataset}},
        "date": "2026-12-24T10:00:00",
        "model": name,
        "thinking_level": "NONE",
        "dataset": "dev",
        "predictions": [predictions],
    }
    if asked is not None:
        saved["attempts"] = [
            {"seconds": dict.fromkeys(asked, 2.0), "seconds_median": 2.0, "seconds_p95": 9.5}
        ]
    (folder / f"results_{name}.json").write_text(json.dumps(saved | changes), encoding="utf-8")


def save_pipeline(folder: Path, rows: list[dict[str, Any]]) -> None:
    run = {
        "model": "gemini",
        "date": "2026-12-23T08:00:00",
        "prompts": {"classifier": PROMPT},
        "datasets": {"dev": DATASET},
    }
    path = folder / "pipeline_results_dev.json"
    path.write_text(json.dumps({"run": run, "rows": rows}), encoding="utf-8")


def row(tid: str, escalate: bool, model_labels: dict[str, Any] | None = None) -> dict[str, Any]:
    saved: dict[str, Any] = {
        "id": tid,
        "text": "SECRET TICKET TEXT",
        "reasons": [{"code": "escalation"}] if escalate else [{"code": "not_covered"}],
    }
    return saved if model_labels is None else saved | {"model_labels": model_labels}


def written(folder: Path) -> str:
    return compare.report(compare.load_all(folder), TICKETS, PROMPT, DATASET)


def sections(text: str) -> dict[str, str]:
    """Each "## heading" of the report with the text below it."""
    parts = text.split("\n## ")[1:]
    return {part.split("\n", 1)[0]: part for part in parts}


def test_a_missing_answer_is_wrong_and_visible(tmp_path: Path) -> None:
    # Asked 4, answered 3: "d" must be escalated and got no valid answer.
    predictions = {"a": labels(), "b": labels(escalate=True), "c": labels(escalate=True)}
    save_classifier(tmp_path, "local", predictions, asked=["a", "b", "c", "d"])
    [result] = compare.load_all(tmp_path)
    scores = compare.count(result, TICKETS)
    assert (scores.asked, scores.valid) == (4, 3)
    assert (scores.missed, scores.missed_unanswered, scores.must_escalate) == (1, 1, 2)
    assert scores.over == 1
    assert scores.correct == {"category": 3, "priority": 3, "escalate": 2, "all_three": 2}
    text = written(tmp_path)
    assert "**1/2 = 50.0% [9%–91%]**; 1 without an answer" in text
    assert "| 2.0 | 9.5 |" in text


def test_missed_escalations_come_before_every_other_score(tmp_path: Path) -> None:
    save_classifier(tmp_path, "local", {"a": labels()})
    text = written(tmp_path)
    assert text.index("Missed escalations") < text.index("Over-escalations")
    assert text.index("Missed escalations") < text.index("All three")


def test_tickets_that_were_never_asked_do_not_count_but_the_run_is_flagged(tmp_path: Path) -> None:
    save_classifier(tmp_path, "gemini", {"a": labels()}, asked=["a", "b"])  # quota used up
    [result] = compare.load_all(tmp_path)
    assert compare.count(result, TICKETS).asked == 2
    assert "incomplete run, only 2 of 4 tickets" in written(tmp_path)


def test_an_older_prompt_is_shown_apart_and_other_tickets_are_left_out(tmp_path: Path) -> None:
    everything = {t.id: labels(t.escalate) for t in TICKETS}
    save_classifier(tmp_path, "local", everything)
    save_classifier(tmp_path, "gemini", everything, prompt="prompt-old")
    save_classifier(tmp_path, "hydrogen", everything, dataset="tickets-old")
    save_classifier(tmp_path, "ancient", everything, run={})
    parts = sections(written(tmp_path))
    fair = parts["Same prompt, same tickets"]
    assert "local" in fair and "gemini" not in fair
    older = parts["Older prompt, not directly comparable"]
    assert "gemini" in older and "prompt-old" in older and "local" not in older
    assert "results_hydrogen.json" in parts["Left out"]
    assert "results_ancient.json" in parts["Left out"]


def test_a_new_run_with_todays_prompt_becomes_the_fair_baseline_by_itself(tmp_path: Path) -> None:
    everything = {t.id: labels(t.escalate) for t in TICKETS}
    save_classifier(tmp_path, "gemini", everything, prompt="prompt-old")
    assert "No result yet" in sections(written(tmp_path))["Same prompt, same tickets"]
    save_classifier(tmp_path, "gemini", everything)  # the same file, measured again
    parts = sections(written(tmp_path))
    assert "gemini" in parts["Same prompt, same tickets"]
    assert "Older prompt, not directly comparable" not in parts


def test_a_locked_set_is_never_part_of_the_comparison(tmp_path: Path) -> None:
    save_classifier(tmp_path, "gemini", {"a": labels()})
    path = tmp_path / "results_gemini.json"
    saved = json.loads(path.read_text(encoding="utf-8")) | {"dataset": "test"}
    path.write_text(json.dumps(saved), encoding="utf-8")
    assert compare.load_all(tmp_path) == []


def test_partly_saved_pipeline_labels_only_give_the_escalation(tmp_path: Path) -> None:
    # Rows from before model_labels existed: escalate is in the reasons, the rest is unknown.
    rows = [row("a", False), row("b", True), row("c", True), row("d", False, labels())]
    save_pipeline(tmp_path, rows)
    [result] = compare.load_all(tmp_path)
    scores = compare.count(result, TICKETS)
    assert scores.correct == {"escalate": 2}
    assert (scores.missed, scores.over) == (1, 1)
    text = written(tmp_path)
    assert "not saved" in text
    assert "only 1 of 4 tickets" in text


def test_pipeline_labels_saved_for_every_ticket_are_all_scored(tmp_path: Path) -> None:
    save_pipeline(tmp_path, [row(t.id, t.escalate, labels(t.escalate)) for t in TICKETS])
    [result] = compare.load_all(tmp_path)
    assert compare.count(result, TICKETS).correct["all_three"] == 4


def test_a_cut_short_pipeline_run_is_not_read(tmp_path: Path) -> None:
    (tmp_path / "pipeline_results_dev.partial.json").write_text("{}", encoding="utf-8")
    assert compare.load_all(tmp_path) == []


def test_two_saved_sources_that_disagree_stop_the_report(tmp_path: Path) -> None:
    save_pipeline(tmp_path, [row("a", True, labels(escalate=False))])
    with pytest.raises(ValueError, match="disagree"):
        compare.load_all(tmp_path)


def test_the_report_never_shows_what_a_ticket_or_a_model_said(tmp_path: Path) -> None:
    save_classifier(tmp_path, "local", {"a": labels(), "c": labels()})
    save_pipeline(tmp_path, [row(t.id, t.escalate) for t in TICKETS])
    assert "SECRET" not in written(tmp_path)


def test_the_saved_gemini_pipeline_run_gives_the_known_numbers() -> None:
    # Computed independently from the file (run of 2026-12-25): 0/35 missed, 5/85 over,
    # escalate 115/120 right, all three labels 101/120.
    result = compare.from_pipeline(EVAL_DIR / "pipeline_results_dev.json")
    scores = compare.count(result, load_tickets(TICKETS_PATH))
    assert (scores.missed, scores.must_escalate) == (0, 35)
    assert (scores.over, scores.asked - scores.must_escalate) == (5, 85)
    assert (scores.correct["escalate"], scores.asked) == (115, 120)
    assert scores.correct["all_three"] == 101


def test_the_command_writes_the_report(tmp_path: Path) -> None:
    target = tmp_path / "report.md"
    compare.main(EVAL_DIR, target)
    assert target.read_text(encoding="utf-8").startswith("# Model comparison")
