"""The general-questions eval: its data and its counting, without model calls."""

from collections import Counter

from fakes import fake_result

from helpdesk.domain.decision import SimpleReason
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
