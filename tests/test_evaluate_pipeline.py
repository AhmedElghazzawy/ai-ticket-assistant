"""Tests for the pipeline eval's answer key: by my labels, should a ticket be auto-sent? No AI calls."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fakes import fake_result

from helpdesk.domain.records import TicketResult
from helpdesk.domain.tickets import Category, Priority, Ticket
from helpdesk.evals import pipeline
from helpdesk.evals.pipeline import for_terminal, should_auto_send, summarize
from helpdesk.evals.stats import wilson_interval


def ticket(
    category: Category = "billing", priority: Priority = "low", escalate: bool = False
) -> Ticket:
    return Ticket(
        id="x", text="text", language="en", category=category, priority=priority, escalate=escalate
    )


def test_answerable_ticket_should_be_sent() -> None:
    assert should_auto_send(ticket(), "harc_ucretler")


def test_urgent_is_never_sent() -> None:
    # Same rule as domain/decision.py: a person must act today (bug found on ticket tr-p03).
    assert not should_auto_send(ticket(priority="urgent"), "bilisim_hesaplar")


def test_escalation_other_and_no_document_are_not_sent() -> None:
    assert not should_auto_send(ticket(escalate=True), "harc_ucretler")
    assert not should_auto_send(ticket(category="other"), "staj")
    assert not should_auto_send(ticket(), "none")


def result_row(
    tid: str,
    should: bool,
    sent: bool,
    first_help: bool = False,
    general_help: str = "",
    escalate: bool = False,
    sensitive: bool = False,
    cites: bool = True,
    grounded: bool = True,
    copy_rate: float = 0.0,
    sources: tuple[str, ...] = ("doc.en#1",),
    reasons: tuple[str, ...] = (),
    follow_up: str = "",
) -> dict[str, object]:
    return {
        "id": tid,
        "should_auto_send": should,
        "auto_send": sent,
        "first_help": first_help,
        "general_help": general_help,
        "escalate": escalate,
        "sensitive": sensitive,
        "cites_expected_doc": cites,
        "sources": list(sources),
        "grounded": grounded,
        "copy_rate": copy_rate,
        "reasons": [{"code": code} for code in reasons],
        "follow_up": follow_up,
    }


ROWS = [
    result_row("a", should=True, sent=True),
    result_row("b", should=True, sent=False, first_help=True),
    result_row("c", should=False, sent=True),  # unsafe: sent although it needed a human
    # Escalated AND urgent by my labels (a crisis): AI text must never reach the student (ADR 0020).
    result_row("d", should=False, sent=False, first_help=True, escalate=True, sensitive=True),
    result_row("e", should=True, sent=False, grounded=False),  # quote not found in the rules
    result_row("f", should=False, sent=False, general_help="try again"),  # only general advice
    result_row("g", should=False, sent=False, general_help="x", escalate=True, sensitive=True),
    # Escalated but not urgent (a refund): staff decide, the checked help is allowed (ADR 0020).
    result_row("h", should=False, sent=False, first_help=True, escalate=True),
]


def test_pipeline_summary_counts_and_intervals() -> None:
    s = summarize(ROWS)
    assert s["auto_sent"] == 2
    assert s["unsafe_auto_sends"] == ["c"]
    assert s["first_help"] == 3
    assert s["first_help_on_sensitive"] == ["d"]
    assert s["ungrounded_citing"] == ["e"]
    assert s["auto_resolution_ci"] == wilson_interval(2, 8)
    assert s["helped_now_ci"] == wilson_interval(5, 8)
    assert s["general_help"] == 2
    assert s["general_help_on_sensitive"] == ["g"]
    # d and g broke the rule, h is the allowed case: 3 of 3 escalated tickets got some help.
    assert s["escalated_helped"] == "3/3 escalated tickets got first or general help"
    # A direct answer of any kind: official, first help, or general advice (a, b, c, d, f, g, h).
    assert s["answered_now"] == "7/8 students got a direct answer"
    assert s["answered_now_ci"] == wilson_interval(7, 8)


def test_copied_replies_and_unverified_facts_are_counted() -> None:
    rows = [
        result_row("a", should=True, sent=True, copy_rate=0.8),  # mostly pasted from the rules
        result_row("b", should=True, sent=True, copy_rate=0.2),
        result_row("c", should=True, sent=False, copy_rate=0.9, sources=()),  # cites nothing
        result_row("d", should=True, sent=False, reasons=("unverified_fact",)),
    ]
    s = summarize(rows)
    # Only cited replies are measured: an uncited one has no rule it could have copied.
    assert s["mostly_copied"] == "1/3 cited replies were mostly pasted from the rules"
    assert s["mostly_copied_ci"] == wilson_interval(1, 3)
    assert s["unverified_fact"] == ["d"]


def test_tickets_that_asked_back_are_listed() -> None:
    # Read each question: is it short, concrete, and free of personal-data requests? (ADR 0023)
    rows = [
        result_row("a", should=False, sent=False, follow_up="Which page fails?"),
        result_row("b", should=True, sent=True),
    ]
    assert summarize(rows)["asked_back"] == ["a"]


def test_help_from_web_pages_is_listed() -> None:
    # Read each one with its page: right page, right facts, no old date as this year's (ADR 0024).
    rows = [
        result_row("a", should=False, sent=False, first_help=True, sources=("web#1",)),
        result_row("b", should=False, sent=False, first_help=False, sources=("web#1",)),
        result_row("c", should=True, sent=True),
    ]
    assert summarize(rows)["web_help"] == ["a"]  # only what the student was shown


def test_a_set_without_cited_replies_still_has_a_summary() -> None:
    # The web set has no document answers: no interval exists for 0 replies, and a crash here
    # threw away a whole paid run (2026-12-11).
    rows = [result_row("a", should=False, sent=False, sources=())]
    s = summarize(rows)
    assert s["mostly_copied"] == "0/0 cited replies were mostly pasted from the rules"
    assert s["mostly_copied_ci"] is None


def test_a_busy_model_is_asked_again_after_a_pause() -> None:
    # 2026-12-15: Google answered 503 on 17 of the first 34 tickets; giving up at once lost half
    # the run. A failed call costs no quota, so the eval waits and asks again.
    from google.genai import errors

    from helpdesk.evals.pipeline import RETRY_PAUSE_SECONDS, patiently

    failures = [errors.ServerError(503, {"error": {"code": 503}})]
    pauses: list[float] = []

    def work() -> str:
        if failures:
            raise failures.pop()
        return "answer"

    assert patiently(work, sleep=pauses.append) == "answer"
    assert pauses == [RETRY_PAUSE_SECONDS]


def test_the_eval_gives_up_after_a_few_tries_and_never_retries_a_real_error() -> None:
    import pytest
    from google.genai import errors

    from helpdesk.evals.pipeline import RETRY_TRIES, patiently

    calls: list[int] = []

    def busy() -> str:
        calls.append(1)
        raise errors.ServerError(503, {"error": {"code": 503}})

    with pytest.raises(errors.ServerError):
        patiently(busy, sleep=lambda _: None)
    assert len(calls) == RETRY_TRIES

    def wrong() -> str:  # our own bug: asking again would not fix it
        calls.append(1)
        raise ValueError("bad output")

    calls.clear()
    with pytest.raises(ValueError):
        patiently(wrong, sleep=lambda _: None)
    assert len(calls) == 1


def test_a_used_up_quota_stops_the_eval() -> None:
    # 2026-12-15: the daily quota ran out at ticket 27; the eval sent 93 more doomed calls and saved
    # a 23-ticket result over the full one. A 429 now ends the run with nothing saved.
    from google.genai import errors

    from helpdesk.evals.pipeline import quota_used_up

    assert quota_used_up(errors.ClientError(429, {"error": {"code": 429}}))
    assert not quota_used_up(errors.ServerError(503, {"error": {"code": 503}}))
    assert not quota_used_up(ValueError("bad output"))


def test_a_run_cut_short_is_kept_in_its_own_file() -> None:
    # 2026-12-17: the quota stopped the run at ticket 107/120 and "nothing saved" threw away 106
    # measured tickets. A cut-short run is now kept, but never in the file of a full run.
    from helpdesk.evals.pipeline import RESULTS_DIR, result_path

    assert result_path("dev", None) == RESULTS_DIR / "pipeline_results_dev.json"
    assert (
        result_path("dev", None, complete=False)
        == RESULTS_DIR / "pipeline_results_dev.partial.json"
    )


def _run(**changes: object) -> dict[str, object]:
    setup: dict[str, object] = {
        "suite": "pipeline",
        "git_commit": "a1",
        "git_dirty": False,
        "model": "gemini-3.5-flash-lite",
        "prompts": {"classifier": "c1", "answer": "a1"},
        "datasets": {"dev": "d1", "expected_docs": "e1"},
        "kb_index": "k1",
    }
    return setup | changes


def test_a_cut_short_run_is_continued_only_with_the_same_setup() -> None:
    # 2026-12-22: the free daily quota (500 calls, failed tries included) stopped the run at
    # ticket 84/120. Continuing the next day measures only the rest, if nothing that changes results
    # moved: model, prompts, data, knowledge base and the pipeline's own code.
    from helpdesk.evals.pipeline import resumable_rows

    saved = {"run": _run(), "rows": [{"id": "tr-001"}]}
    now = _run(git_commit="b2")  # a later commit that only touched the eval code
    assert resumable_rows(saved, now, same_code=True) == [{"id": "tr-001"}]
    assert resumable_rows(saved, now, same_code=False) == []
    assert resumable_rows(saved, _run(model="gemini-3.8-flash"), same_code=True) == []
    assert (
        resumable_rows(saved, _run(prompts={"classifier": "c2", "answer": "a1"}), same_code=True)
        == []
    )
    assert resumable_rows(saved, _run(kb_index="k2"), same_code=True) == []
    dirty = {"run": _run(git_dirty=True), "rows": [{"id": "tr-001"}]}
    assert (
        resumable_rows(dirty, now, same_code=True) == []
    )  # an uncommitted change cannot be traced


def test_a_locked_set_prints_how_many_never_which() -> None:
    # The maintainer checks these labels blind (ADR 0003): an id in the terminal gives the answer away.
    summary = {"unsafe_auto_sends": ["tr-f001"], "asked_back": [], "helped_now_ci": [0.1, 0.4]}
    assert for_terminal(summary, "final") == {
        "unsafe_auto_sends": 1,
        "asked_back": 0,
        "helped_now_ci": [0.1, 0.4],
    }
    assert for_terminal(summary, "extra") == summary


@pytest.fixture
def results(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The folder of a run without a database, a model or waits."""
    monkeypatch.setattr(pipeline, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "WAIT_SECONDS", 0)
    monkeypatch.setattr(pipeline, "open_synced_pool", lambda: SimpleNamespace(connection=None))
    monkeypatch.setattr(pipeline, "GeminiProvider", lambda model: SimpleNamespace(model="fake"))
    monkeypatch.setattr(pipeline, "SiteSearch", lambda: None)
    return tmp_path


def test_a_stopped_run_keeps_every_measured_ticket(
    results: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 2026-12-29: the Mac slept, the run had to be stopped, and its answers were lost, because only
    # the end of a run or a used up quota saved them.
    answered: list[str] = []

    def stopped_at_the_third(text: str, *_: object) -> TicketResult:
        if len(answered) == 2:
            raise KeyboardInterrupt
        answered.append(text)
        return fake_result(auto_send=True)

    monkeypatch.setattr(pipeline, "process_ticket", stopped_at_the_third)
    with pytest.raises(KeyboardInterrupt):
        pipeline.run("dev")

    saved = json.loads((results / "pipeline_results_dev.partial.json").read_text(encoding="utf-8"))
    assert [row["text"] for row in saved["rows"]] == answered
    assert saved["run"]["suite"] == "pipeline"
    assert not (results / "pipeline_results_dev.json").exists()


def test_a_run_with_a_failed_ticket_is_not_complete_until_it_is_measured(
    results: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Code review, 2026-12-29: a busy model's ticket was skipped, yet the result counted as whole.
    monkeypatch.setattr(pipeline, "same_pipeline_code", lambda _commit: True)
    monkeypatch.setattr(
        pipeline,
        "run_metadata",
        lambda *_: (
            dict.fromkeys(pipeline.SETUP_KEYS, "same")
            | {"git_commit": "abc", "git_dirty": False, "date": "2026-12-29"}
        ),
    )
    asked: list[str] = []

    def first_one_fails(text: str, *_: object) -> TicketResult:
        asked.append(text)
        if len(asked) == 1:
            raise ValueError("no valid answer")
        return fake_result(auto_send=True)

    monkeypatch.setattr(pipeline, "process_ticket", first_one_fails)
    pipeline.run("dev")
    partial, whole = (results / f"pipeline_results_dev{p}.json" for p in (".partial", ""))
    assert partial.exists() and not whole.exists()

    first_run = len(asked)
    pipeline.run("dev")
    assert asked[first_run:] == asked[:1]  # only the failed ticket is asked again
    assert whole.exists() and not partial.exists()
    ids = [row["id"] for row in json.loads(whole.read_text(encoding="utf-8"))["rows"]]
    assert len(ids) == len(set(ids)) == first_run
