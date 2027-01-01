"""Tests for running and scoring the classifier eval: hand-made tickets and predictions, no AI calls."""

import json
from pathlib import Path
from typing import Any

import pytest
from google.genai import errors

from helpdesk.ai.provider import Output, Thinking
from helpdesk.domain.outputs import Classification
from helpdesk.domain.tickets import Ticket
from helpdesk.evals import classifier, compare, report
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
    digest = "abc"
    replies_with_thinking = 0

    def __init__(self, *outcomes: Classification | BaseException) -> None:
        self.outcomes = list(outcomes)

    def generate_json(
        self, stage: str, system: str, contents: str, schema: type[Output], thinking: Thinking
    ) -> Output:
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return schema.model_validate(outcome.model_dump())

    def thinking_used(self, wanted: Thinking) -> str:
        return "ON" if self.replies_with_thinking else "NONE"

    def details(self) -> dict[str, Any]:
        return {"digest": self.digest, "num_ctx": 16}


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


def local_run(
    monkeypatch: pytest.MonkeyPatch, folder: Path, llm: ScriptedLLM, run_count: int = 1
) -> None:
    """The whole local eval on three tickets, with the model and the folder replaced."""
    monkeypatch.setattr(classifier, "OllamaProvider", lambda _model: llm)
    monkeypatch.setattr(classifier, "load_tickets", lambda _path: TICKETS)
    monkeypatch.setattr(classifier, "RESULTS_DIR", folder / "eval")
    classifier.run("high", "dev", llm.model, run_count, "ollama")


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
    assert saved["ollama"] == {"digest": "abc", "num_ctx": 16}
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


def files(folder: Path) -> list[str]:
    return sorted(path.name for path in (folder / "eval").glob("*"))


PARTIAL, FINAL = "results_ollama_m_4b.partial.json", "results_ollama_m_4b.json"


def stopped_after_two(monkeypatch: pytest.MonkeyPatch, folder: Path) -> None:
    """A local run whose server dies while it answers ticket "c"."""
    llm = ScriptedLLM(GOOD, NoValidAnswer("cut off"), OllamaUnusable("server gone"))
    llm.replies_with_thinking = 2
    with pytest.raises(OllamaUnusable, match=rf"server gone.*{PARTIAL}.*same command"):
        local_run(monkeypatch, folder, llm)


def test_a_run_that_stops_before_any_answer_leaves_no_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    with pytest.raises(OllamaUnusable, match="^server gone$"):
        local_run(monkeypatch, tmp_path, ScriptedLLM(OllamaUnusable("server gone")))
    assert files(tmp_path) == []


def test_a_stopped_local_run_continues_where_it_was(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stopped_after_two(monkeypatch, tmp_path)
    assert files(tmp_path) == [PARTIAL]  # never under the final name
    assert compare.load_all(tmp_path / "eval") == []

    llm = ScriptedLLM(GOOD)  # only "c" is asked
    local_run(monkeypatch, tmp_path, llm)
    assert files(tmp_path) == [FINAL]
    saved = json.loads((tmp_path / "eval" / FINAL).read_text(encoding="utf-8"))
    assert list(saved["attempts"][0]["seconds"]) == ["a", "b", "c"]
    assert saved["attempts"][0]["failures"] == {"b": "cut off"}  # a failure is not asked again
    assert saved["run"]["continues"]["tickets"] == 2
    assert {"git_commit", "date"} <= saved["run"]["continues"].keys()
    assert saved["thinking_level"] == "ON"  # known from the first part


def test_an_interrupted_second_run_continues_too(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    with pytest.raises(KeyboardInterrupt):
        local_run(
            monkeypatch, tmp_path, ScriptedLLM(GOOD, GOOD, GOOD, GOOD, KeyboardInterrupt()), 2
        )
    assert files(tmp_path) == [PARTIAL]
    local_run(monkeypatch, tmp_path, ScriptedLLM(GOOD, GOOD), 2)
    saved = json.loads((tmp_path / "eval" / FINAL).read_text(encoding="utf-8"))
    assert [attempt["attempted"] for attempt in saved["attempts"]] == [3, 3]


def test_an_uninterrupted_run_does_not_claim_to_continue(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    local_run(monkeypatch, tmp_path, ScriptedLLM(GOOD, GOOD, GOOD))
    saved = json.loads((tmp_path / "eval" / FINAL).read_text(encoding="utf-8"))
    assert "continues" not in saved["run"]


def test_another_setup_starts_over_and_says_so(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    stopped_after_two(monkeypatch, tmp_path)
    llm = ScriptedLLM(GOOD, GOOD, GOOD)  # every ticket is asked again
    llm.digest = "new build"
    local_run(monkeypatch, tmp_path, llm)
    assert "Starting over" in (out := capsys.readouterr().out) and "digest" in out
    saved = json.loads((tmp_path / "eval" / FINAL).read_text(encoding="utf-8"))
    assert saved["attempts"][0]["no_valid_answer"] == 0
    assert "continues" not in saved["run"]


@pytest.mark.parametrize("key", ["digest", "num_ctx", "prompt", "dataset", "runs"])
def test_progress_is_only_used_for_exactly_the_same_setup(key: str) -> None:
    setup = {"digest": "a", "num_ctx": 1, "prompt": "p", "dataset": "d", "runs": 1}
    progress = {"setup": setup, "attempts": []}
    assert classifier.changed_setup(progress, setup) == []
    assert classifier.changed_setup(progress, setup | {key: "other"}) == [key]


@pytest.mark.parametrize("finished", [True, False])
def test_two_models_never_share_a_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, finished: bool
) -> None:
    # "m:4b" and "m_4b" give the same file name: neither a result nor hours of progress may be lost.
    if finished:
        local_run(monkeypatch, tmp_path, ScriptedLLM(GOOD, GOOD, GOOD))
    else:
        stopped_after_two(monkeypatch, tmp_path)
    [path] = (tmp_path / "eval").iterdir()
    before = path.read_text(encoding="utf-8")

    other = ScriptedLLM(GOOD, GOOD, GOOD)
    other.model = "m_4b"
    with pytest.raises(OllamaUnusable, match=rf"{path.name} holds the result of m:4b"):
        local_run(monkeypatch, tmp_path, other)
    assert len(other.outcomes) == 3  # stopped before the first ticket
    assert path.read_text(encoding="utf-8") == before


def test_the_same_model_can_be_measured_again(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    local_run(monkeypatch, tmp_path, ScriptedLLM(GOOD, GOOD, GOOD))
    local_run(monkeypatch, tmp_path, ScriptedLLM(GOOD, GOOD, GOOD))
    assert files(tmp_path) == [FINAL]


def test_the_progress_is_replaced_in_one_step(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # A crash while writing must leave the old progress readable.
    path = tmp_path / PARTIAL
    path.write_text("old", encoding="utf-8")

    def crash(_self: Path, _target: Path) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", crash)
    with pytest.raises(OSError, match="disk full"):
        report.replace_file(path, "new")
    assert path.read_text(encoding="utf-8") == "old"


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
