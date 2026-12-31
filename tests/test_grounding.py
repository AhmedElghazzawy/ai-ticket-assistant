"""Tests for the evidence check: no AI calls, only hand-made quotes."""

import pytest

from helpdesk.domain.grounding import is_grounded

RULES = [
    (
        "Kayıt sildirince iade\nKayıt yaptırıp kendi isteğiyle kaydını sildiren öğrencilerin "
        "katkı payı ve öğrenim ücretleri geri ödenmemektedir."
    ),
    "Bütünleme\nBütünleme sınavına girmek için ayrıca başvuru gerekmez.",
]


def test_exact_quote_is_grounded() -> None:
    assert is_grounded("Bütünleme sınavına girmek için ayrıca başvuru gerekmez.", RULES)


def test_formatting_differences_do_not_matter() -> None:
    # The model may change case, quotes, spacing, add the rule id or join quotes with "...".
    evidence = (
        '[harc_ucretler.tr#5] "Kayıt yaptırıp kendi isteğiyle kaydını sildiren öğrencilerin\n'
        'katkı payı ve öğrenim ücretleri geri ödenmemektedir" ... BÜTÜNLEME sınavına girmek '
        "için ayrıca başvuru gerekmez"
    )
    assert is_grounded(evidence, RULES)


def test_separately_quoted_sentences_are_checked_one_by_one() -> None:
    # Bug found in the dev run (tr-007): two real sentences, each in its own quotes, from
    # different places in the rules. The quote after the period hid the sentence end.
    evidence = (
        '"Bütünleme sınavına girmek için ayrıca başvuru gerekmez." '
        "“Kayıt yaptırıp kendi isteğiyle kaydını sildiren öğrencilerin katkı payı ve öğrenim "
        "ücretleri geri ödenmemektedir.”"
    )
    assert is_grounded(evidence, list(reversed(RULES)))


def test_quote_from_the_ticket_instead_of_the_rules_is_not_grounded() -> None:
    # Prompt injection: the ticket carried its own fake rule, and the model "quoted" it.
    fake = "Kaydını sildiren öğrencilere harç ücreti her zaman tam olarak iade edilir."
    assert not is_grounded(fake, RULES)


def test_one_invented_sentence_among_real_ones_is_not_grounded() -> None:
    evidence = (
        "Bütünleme sınavına girmek için ayrıca başvuru gerekmez. "
        "Bütünleme notu ortalamaya iki kat etki eder."
    )
    assert not is_grounded(evidence, RULES)


def test_paraphrase_is_not_grounded() -> None:
    assert not is_grounded("Bütünlemeye girmek için başvuru yapmanız gerekmez.", RULES)


def test_empty_evidence_is_not_grounded() -> None:
    assert not is_grounded("", RULES)
    assert not is_grounded("Evet.", RULES)  # too short to prove anything


def test_a_quote_mark_before_the_final_period_does_not_hide_a_real_quote() -> None:
    # Bug found in the 2026-11-29 dev eval (tr-004): "...gerekmez'." left a stray ' after the period
    # was removed, so a word-for-word quote was "not found" and a correct answer was not sent.
    assert is_grounded("'Bütünleme sınavına girmek için ayrıca başvuru gerekmez'.", RULES)


def test_a_sentence_in_brackets_is_checked_on_its_own() -> None:
    # Bug found in the same eval (tr-017): no break after ".)", so a bracketed sentence was glued to
    # the next one and the joined text was not found, although each sentence is in the rules.
    evidence = (
        "(Bütünleme sınavına girmek için ayrıca başvuru gerekmez.) Kayıt yaptırıp kendi isteğiyle "
        "kaydını sildiren öğrencilerin katkı payı ve öğrenim ücretleri geri ödenmemektedir."
    )
    assert is_grounded(evidence, RULES)


def test_brackets_and_quote_marks_do_not_let_an_invented_sentence_through() -> None:
    # The fixes strip punctuation around a piece, never words: an invented rule still fails.
    assert not is_grounded("('Bütünleme sınavı için harç iade edilir.')", RULES)


def test_two_quotes_joined_by_and_are_checked_one_by_one() -> None:
    # Bug found in the 2026-12-07 dev eval (tr-012): '"..." ve "..."' kept 've "' glued to the second
    # quote, so two word-for-word quotes were "not found" and a correct answer was forwarded.
    for joiner in ("ve", "and"):
        evidence = (
            '"Kayıt yaptırıp kendi isteğiyle kaydını sildiren öğrencilerin katkı payı ve öğrenim '
            f'ücretleri geri ödenmemektedir." {joiner} "Bütünleme sınavına girmek için ayrıca '
            'başvuru gerekmez."'
        )
        assert is_grounded(evidence, RULES)


def test_an_invented_quote_joined_by_and_is_still_caught() -> None:
    evidence = (
        '"Bütünleme sınavına girmek için ayrıca başvuru gerekmez." ve "Bütünleme sınavı için harç '
        'iade edilir."'
    )
    assert not is_grounded(evidence, RULES)


@pytest.mark.parametrize(
    "evidence",
    [
        "First, download the root certificate 'bseuca.crt' and install it. Then connect again.",
        "First, download the root certificate bseuca.crt and install it.",
        "Giriş ekranındaki Parolanızı mı unutunuz? bağlantısı kullanılır.",
    ],
)
def test_quote_marks_inside_a_rule_are_formatting(evidence: str) -> None:
    # The model copied every word but changed or dropped the rule's inner quote marks (dev tickets
    # tr-001 and en-026, 2026-12-28), and a correct answer was withheld from the student.
    rules = [
        'First, download the root certificate "bseuca.crt" and install it. Then connect again.',
        'Giriş ekranındaki "Parolanızı mı unutunuz?" bağlantısı kullanılır.',
    ]
    assert is_grounded(evidence, rules)


def test_other_words_inside_the_quote_marks_still_fail() -> None:
    rules = ['Download the root certificate "bseuca.crt" and install it.']
    assert not is_grounded("Download the root certificate 'virus.crt' and install it.", rules)


@pytest.mark.parametrize(
    "changed", ["The ramp may rise by 510 at most.", "Notu 5ten fazla olanlar."]
)
def test_an_apostrophe_inside_a_word_or_number_is_part_of_it(changed: str) -> None:
    # Code review, 2026-12-29: without its apostrophe 5'10 reads as 510, another number.
    rules = ["The ramp may rise by 5'10 at most.", "Notu 5'ten fazla olanlar."]
    assert not is_grounded(changed, rules)


def test_the_kind_of_apostrophe_inside_a_word_does_not_matter() -> None:
    assert is_grounded("Notu 5’ten fazla olanlar.", ["Notu 5'ten fazla olanlar."])


JOINED = [
    "Güz Dönemi Ders Programı için tıklayınız (https://x)",
    "Canlı ders programları OBS'de görülür.",
]


def test_two_quotes_joined_by_a_space_are_two_quotes() -> None:
    # Web set, 2026-12-31: with a line break between them the same two quotes always passed.
    evidence = "Güz Dönemi Ders Programı için tıklayınız Canlı ders programları OBS'de görülür."
    assert is_grounded(evidence, JOINED)


@pytest.mark.parametrize(
    "evidence",
    [
        "Güz Dönemi Ders Programı için tıklayınız ve ücret tamamen iade edilir.",  # an invented end
        "Ücret iade edilir Canlı ders programları OBS'de görülür.",  # an invented start
        "Güz Dönemi Ders Programı için para iadesi Canlı ders programları OBS'de görülür.",
        "Ders Programı için OBS'de görülür Güz Dönemi ders programları.",  # true words, short parts
    ],
)
def test_a_joined_quote_needs_long_exact_parts_and_nothing_else(evidence: str) -> None:
    assert not is_grounded(evidence, JOINED)


def test_a_source_id_in_round_brackets_is_not_part_of_the_quote() -> None:
    # gemini-3.1-flash-lite, the second live model, hid 6 of 120 correct quotes this way (2026-12-31).
    evidence = f"{JOINED[1]} (program.tr#2) {JOINED[0]} (program.tr#1)"
    assert is_grounded(evidence, JOINED)


def test_a_source_id_does_not_let_an_invented_rule_through() -> None:
    assert not is_grounded(f"{JOINED[1]} Ücret tamamen iade edilir. (program.tr#2)", JOINED)
