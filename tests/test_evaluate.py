"""Tests for running and scoring the classifier eval: hand-made tickets and predictions, no AI calls."""

import json
from pathlib import Path
from typing import Any

import pytest
from google.genai import errors

from helpdesk.ai.provider import Output, Thinking
from helpdesk.domain.outputs import Classification
from helpdesk.domain.tickets import Ticket
from helpdesk.evals import classifier, compare
from helpdesk.evals.classifier import predict_all, score
from helpdesk.evals.ollama import NoValidAnswer, OllamaUnusable
from helpdesk.evals.stats import wilson_interval


def ticket(tid: str, escalate: bool = False) -> Ticket:
    return Ticket(
        id=tid,
        text="text",
        language="en",
        category="billing",
        priority="medium",
        escalate=escalate,
    )


def prediction(category: str = "billing", escalate: bool = False) -> dict[str, Any]:
    return {"reason": "r", "category": category, "priority": "medium", "escalate": escalate}


TICKETS = [ticket("a"), ticket("b"), ticket("c", escalate=True)]
PREDICTIONS = {
    "a": prediction(),
    "b": prediction(category="other"),  # wrong category
    "c": prediction(),  # needed a human, not escalated
}
ALL = {"a", "b", "c"}


def test_accuracy_comes_with_its_interval() -> None:
    result = score(TICKETS, PREDICTIONS, ALL)
    assert result["n"] == 3
    assert result["category"] == pytest.approx(2 / 3)
    assert result["category_ci"] == wilson_interval(2, 3)
    assert result["all_three"] == pytest.approx(1 / 3)
    assert result["all_three_ci"] == wilson_interval(1, 3)


def test_missed_escalation_is_reported() -> None:
    assert score(TICKETS, PREDICTIONS, ALL)["missed_escalations"] == ["c"]


def test_a_ticket_without_a_valid_answer_is_wrong_in_every_label() -> None:
    # "b" and "c" were asked and gave no valid answer; "c" needed a person.
    result = score(TICKETS, {"a": prediction()}, ALL)
    assert (result["n"], result["valid"]) == (3, 1)
    for key in ("category", "priority", "escalate", "all_three", "priority_within_one"):
        assert result[key] == pytest.approx(1 / 3)
        assert result[f"{key}_ci"] == wilson_interval(1, 3)
    assert result["missed_escalations"] == ["c"]
    assert result["over_escalations"] == []


def test_a_ticket_that_was_never_asked_is_not_scored() -> None:
    result = score(TICKETS, {"a": prediction()}, {"a"})  # then the Gemini quota was used up
    assert (result["n"], result["category"], result["missed_escalations"]) == (1, 1.0, [])


def test_nothing_asked_scores_nothing() -> None:
    assert score(TICKETS, {}, set()) == {"n": 0, "valid": 0}


class ScriptedLLM:
    """Gives the prepared outcomes in order; an exception is raised instead of returned."""

    model = "m:4b"

    def __init__(self, *outcomes: Classification | Exception) -> None:
        self.outcomes = list(outcomes)

    def generate_json(
        self, stage: str, system: str, contents: str, schema: type[Output], thinking: Thinking
    ) -> Output:
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return schema.model_validate(outcome.model_dump())

    def thinking_used(self) -> str:
        return "NONE"

    def details(self) -> dict[str, Any]:
        return {"digest": "abc"}


GOOD = Classification(reason="r", category="billing", priority="medium", escalate=False)


def test_a_ticket_without_a_valid_answer_is_counted_not_forgotten() -> None:
    llm = ScriptedLLM(GOOD, NoValidAnswer("cut off"), GOOD)
    [run] = predict_all(TICKETS, llm, "high", 1, wait_seconds=0)
    summary = run.summary()
    assert list(run.predictions) == ["a", "c"]
    assert (summary["attempted"], summary["no_valid_answer"]) == (3, 1)
    assert summary["failures"] == {"b": "cut off"}
    assert list(summary["seconds"]) == ["a", "b", "c"]  # a failed ticket costs time too


def test_a_ticket_after_the_quota_is_gone_was_never_asked() -> None:
    used_up = errors.ClientError(429, {"error": {"message": "quota"}})
    [run] = predict_all(TICKETS, ScriptedLLM(GOOD, used_up), "high", 2, wait_seconds=0)
    assert run.summary()["attempted"] == 1
    assert run.failures == {}


def local_run(monkeypatch: pytest.MonkeyPatch, folder: Path, llm: ScriptedLLM) -> None:
    """The whole local eval on three tickets, with the model and the folder replaced."""
    monkeypatch.setattr(classifier, "OllamaProvider", lambda _model: llm)
    monkeypatch.setattr(classifier, "load_tickets", lambda _path: TICKETS)
    monkeypatch.setattr(classifier, "RESULTS_DIR", folder / "eval")
    classifier.run("high", "dev", "m:4b", 1, "ollama")


def test_a_local_run_saves_what_really_happened(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def no_waiting(seconds: float) -> None:
        assert seconds == 0  # no request-per-minute limit on this computer

    monkeypatch.setattr("time.sleep", no_waiting)
    local_run(monkeypatch, tmp_path, ScriptedLLM(GOOD, NoValidAnswer("cut off"), GOOD))
    [path] = (tmp_path / "eval").iterdir()
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert path.name == "results_ollama_m_4b.json"
    assert (saved["provider"], saved["model"], saved["thinking_level"]) == (
        "ollama",
        "m:4b",
        "NONE",
    )
    assert saved["ollama"] == {"digest": "abc"}
    assert saved["attempts"][0]["no_valid_answer"] == 1
    assert saved["attempts"][0]["seconds_p95"] is not None
    assert (saved["score_run1"]["n"], saved["score_run1"]["valid"]) == (3, 2)


def test_the_saved_scores_and_the_comparison_agree(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    over = GOOD.model_copy(update={"escalate": True})
    local_run(monkeypatch, tmp_path, ScriptedLLM(GOOD, over, NoValidAnswer("cut off")))
    [path] = (tmp_path / "eval").iterdir()
    saved = json.loads(path.read_text(encoding="utf-8"))["score_run1"]
    result = compare.from_classifier(path)
    assert result is not None
    counted = compare.count(result, TICKETS)
    assert (counted.asked, counted.valid) == (saved["n"], saved["valid"]) == (3, 2)
    assert counted.missed == len(saved["missed_escalations"]) == 1
    assert counted.over == len(saved["over_escalations"]) == 1
    for name, right in counted.correct.items():
        assert right / counted.asked == pytest.approx(saved[name])
    assert "1 of 3 asked tickets got no valid answer: counted as wrong" in capsys.readouterr().out


def test_a_run_that_must_stop_saves_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    with pytest.raises(OllamaUnusable):
        local_run(monkeypatch, tmp_path, ScriptedLLM(GOOD, OllamaUnusable("server gone")))
    assert list(tmp_path.iterdir()) == []


SECRETS = [t.model_copy(update={"text": "SECRET TICKET"}) for t in TICKETS]


def printed(dataset: str, capsys: pytest.CaptureFixture[str]) -> str:
    """What the terminal shows for one wrong category, one over-escalation and one missing answer."""
    run = classifier.Run(
        predictions={
            "a": prediction(category="other") | {"reason": "SECRET REASON"},
            "b": prediction(escalate=True) | {"reason": "SECRET REASON"},
        },
        seconds={"a": 1.0, "b": 1.0, "c": 1.0},
        failures={"c": "cut off"},
    )
    second = classifier.Run({"a": prediction(), "b": prediction()}, {"a": 1.0, "b": 1.0})
    results = {
        "model": "m",
        "thinking_level": "NONE",
        "dataset": dataset,
        "runs": 2,
        "attempts": [run.summary(), second.summary()],
        **dict.fromkeys(
            ("score_run1", "score_run1_tr", "score_run1_en"),
            score(SECRETS, run.predictions, run.seconds),
        ),
        "consistency": classifier.consistency(run.predictions, second.predictions),
    }
    classifier.print_report(results)
    classifier.print_mistakes(SECRETS, run, dataset)
    return capsys.readouterr().out


def test_the_terminal_shows_ids_and_labels_but_never_what_was_written(
    capsys: pytest.CaptureFixture[str],
) -> None:
    out = printed("dev", capsys)
    assert "SECRET" not in out
    assert "missed escalations: ['c']" in out
    assert "over-escalations:   ['b']" in out
    assert "- a | category: model=other mine=billing" in out
    assert "- c | no valid answer" in out
    assert "Mistakes in run 1: 3 of 3 tickets" in out


@pytest.mark.parametrize("dataset", ["test", "realistic"])
def test_a_locked_set_shows_only_counts(dataset: str, capsys: pytest.CaptureFixture[str]) -> None:
    # The maintainer checks the labels of the locked sets blind (ADR 0003).
    out = printed(dataset, capsys)
    assert "missed escalations: 1\n" in out
    assert "over-escalations:   1\n" in out
    assert "changed: 2" in out
    assert "Mistakes in run 1: 3 of 3 tickets" in out
    assert "['" not in out and "\n- " not in out and "mine=" not in out


def test_an_unexpected_error_is_shown_without_its_message(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # A pydantic error quotes the model's reply, which can repeat the ticket.
    llm = ScriptedLLM(ValueError("SECRET REPLY"), GOOD, GOOD)
    predict_all(TICKETS, llm, "high", 1, wait_seconds=0)
    out = capsys.readouterr().out
    assert "a ERROR ValueError" in out
    assert "SECRET" not in out


def test_a_second_run_that_never_started_does_not_break_the_report(
    capsys: pytest.CaptureFixture[str],
) -> None:
    results = {
        "model": "m",
        "thinking_level": "HIGH",
        "dataset": "dev",
        "runs": 2,
        "attempts": [classifier.Run(PREDICTIONS, dict.fromkeys(ALL, 1.0)).summary()],
        **dict.fromkeys(
            ("score_run1", "score_run1_tr", "score_run1_en"), score(TICKETS, PREDICTIONS, ALL)
        ),
        "consistency": classifier.consistency(PREDICTIONS, {}),
    }
    classifier.print_report(results)
    assert "consistency" not in capsys.readouterr().out
