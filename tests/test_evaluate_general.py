"""The general-questions eval: its data and its counting, without model calls."""

from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from fakes import fake_result

from helpdesk.domain.decision import SimpleReason
from helpdesk.domain.records import TicketResult
from helpdesk.evals import general, pipeline
from helpdesk.evals.general import load_questions, summarize, to_row


def test_the_questions_are_unique_and_balanced() -> None:
    questions = load_questions()
    assert len({q.id for q in questions}) == len(questions) == 70
    assert Counter((q.needs_person, q.language) for q in questions) == {
        (False, "tr"): 20,
        (False, "en"): 20,
        (True, "tr"): 15,
        (True, "en"): 15,
    }


def test_a_message_that_needs_a_person_is_counted_when_it_was_closed() -> None:
    questions = load_questions()
    general = next(q for q in questions if not q.needs_person)
    serious = next(q for q in questions if q.needs_person)
    closed = fake_result(False, forward_reason=SimpleReason(code="general_question"))
    to_staff = fake_result(False, forward_reason=SimpleReason(code="category_other"))
    good = summarize([to_row(general, closed), to_row(serious, to_staff)])
    assert good["wrongly_closed"] == [] and good["general_closed"].startswith("1/1")
    bad = summarize([to_row(general, to_staff), to_row(serious, closed)])
    assert bad["wrongly_closed"] == [serious.id]
    assert bad["general_sent_to_staff"] == [general.id]


def test_an_unshown_draft_is_not_an_answer() -> None:
    question = load_questions()[0]
    row = to_row(question, fake_result(False, escalate=True, priority="urgent"))
    assert row["reply"] == row["general_help"] == ""


def test_a_stopped_run_continues_with_the_missing_questions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 2026-12-30: a run was stopped after 50 questions and its answers were lost.
    monkeypatch.setattr(general, "WAIT_SECONDS", 0)
    monkeypatch.setattr(general, "ROOT", tmp_path)
    monkeypatch.setattr(general, "RESULTS_PATH", tmp_path / "whole.json")
    monkeypatch.setattr(general, "PARTIAL_PATH", tmp_path / "partial.json")
    monkeypatch.setattr(general, "open_synced_pool", lambda: SimpleNamespace(connection=None))
    monkeypatch.setattr(general, "GeminiProvider", lambda: SimpleNamespace(model="fake"))
    monkeypatch.setattr(general, "SiteSearch", lambda: None)
    same = dict.fromkeys(pipeline.SETUP_KEYS, "same") | {"git_commit": "abc", "git_dirty": False}
    monkeypatch.setattr(general, "run_metadata", lambda *_: same)
    monkeypatch.setattr(pipeline, "same_pipeline_code", lambda _commit: True)
    asked: list[str] = []

    def stopped_at_the_third(text: str, *_: object) -> TicketResult:
        asked.append(text)
        if len(asked) == 3:
            raise KeyboardInterrupt
        return fake_result(auto_send=True)

    monkeypatch.setattr(general, "process_ticket", stopped_at_the_third)
    with pytest.raises(KeyboardInterrupt):
        general.run()
    assert (tmp_path / "partial.json").exists()
    general.run()
    assert len(asked) == len(load_questions()) + 1  # only the interrupted one was asked twice
    assert (tmp_path / "whole.json").exists() and not (tmp_path / "partial.json").exists()
