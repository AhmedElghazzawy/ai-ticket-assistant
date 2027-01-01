"""Tests for cleaning the drafted reply: no AI calls."""

import pytest

from helpdesk.ai.answer import steps_on_own_lines, strip_source_note


@pytest.mark.parametrize(
    "reply",
    [
        "Bütünleme için başvuru gerekmez. (Kaynak: Yönetmelik, Madde 19)",
        "Bütünleme için başvuru gerekmez. (Kaynak: Yönetmelik (Resmî Gazete, sayı 30824), Madde 19).",
        "Bütünleme için başvuru gerekmez.\n\n(kaynak: Yönetmelik)  ",
    ],
)
def test_source_note_at_the_end_is_removed(reply: str) -> None:
    # The system shows the real sources from the cited chunk ids; the model must not name them.
    assert strip_source_note(reply) == "Bütünleme için başvuru gerekmez."


def test_english_source_note_is_removed() -> None:
    assert strip_source_note("No application is needed. (Source: Regulation, Article 19)") == (
        "No application is needed."
    )


def test_other_brackets_are_kept() -> None:
    reply = "Log in to OBS (obs.bilecik.edu.tr) first."
    assert strip_source_note(reply) == reply


def test_inline_numbered_steps_go_on_their_own_lines() -> None:
    # The model often writes a list on one line although the prompt asks for one step per line.
    reply = "Yapmanız gerekenler: 1. Dilekçe hazırlayın. 2. Birime başvurun."
    assert (
        steps_on_own_lines(reply)
        == "Yapmanız gerekenler:\n1. Dilekçe hazırlayın.\n2. Birime başvurun."
    )


def test_a_step_after_a_closing_bracket_starts_a_new_line() -> None:
    # gen-033 (2026-12-30): "(Samimi bir bağ kurar.) 2. ..." kept the whole list on one line.
    reply = "Şunları sorun: 1. Ekip kaç kişi? (Kısa tutun.) 2. İlk hedef nedir?"
    assert steps_on_own_lines(reply) == (
        "Şunları sorun:\n1. Ekip kaç kişi? (Kısa tutun.)\n2. İlk hedef nedir?"
    )


def test_steps_already_on_their_own_lines_are_kept() -> None:
    reply = "Do this:\n1. Log in.\n2. Reset it."
    assert steps_on_own_lines(reply) == reply


@pytest.mark.parametrize(
    "reply",
    [
        "Başvuru gerekmez. 2. sınıf öğrencileri de başvurabilir.",  # one number is not a list
        "Yönetmelik Madde 19. fıkra uyarınca başvuru gerekmez.",  # not after a sentence end
    ],
)
def test_numbers_inside_normal_sentences_are_kept(reply: str) -> None:
    assert steps_on_own_lines(reply) == reply
