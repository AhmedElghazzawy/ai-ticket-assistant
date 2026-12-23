"""Tests for the copy rate: how much of a reply is pasted word for word from the rules."""

from helpdesk.evals.copying import copy_rate

RULE = (
    "Objections to exam results are made in writing to the faculty within five working days "
    "after the results are announced."
)


def test_a_pasted_rule_is_fully_copied() -> None:
    assert copy_rate(RULE, [RULE]) == 1.0


def test_case_and_punctuation_do_not_hide_a_copy() -> None:
    assert copy_rate(RULE.upper().replace(" ", " , "), [RULE]) == 1.0


def test_an_explanation_in_own_words_is_not_copied() -> None:
    own_words = "You have five working days from the announcement; write to your faculty."
    assert copy_rate(own_words, [RULE]) == 0.0


def test_a_reply_that_pastes_part_of_a_rule_is_partly_copied() -> None:
    partly = "Don't worry, there is still time. Objections to exam results are made in writing."
    assert 0.0 < copy_rate(partly, [RULE]) < 1.0


def test_a_reply_too_short_to_measure_counts_as_not_copied() -> None:
    assert copy_rate("Yes, you can.", [RULE]) == 0.0
