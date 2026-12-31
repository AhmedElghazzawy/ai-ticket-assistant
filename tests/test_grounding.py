"""Tests for the evidence check: no AI calls, only hand-made quotes."""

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


def test_a_source_id_in_round_brackets_is_not_part_of_the_quote() -> None:
    # gemini-3.1-flash-lite, the second live model, writes ids this way: correct answers were hidden.
    evidence = (
        "Bütünleme sınavına girmek için ayrıca başvuru gerekmez. (sinavlar.tr#4) Kayıt yaptırıp kendi "
        "isteğiyle kaydını sildiren öğrencilerin katkı payı ve öğrenim ücretleri geri ödenmemektedir. "
        "(harc_ucretler.tr#5)"
    )
    assert is_grounded(evidence, RULES)


def test_a_source_id_does_not_let_an_invented_rule_through() -> None:
    evidence = (
        "Bütünleme sınavına girmek için ayrıca başvuru gerekmez. (sinavlar.tr#4) "
        "Bütünleme ücreti her öğrenciye iade edilir. (sinavlar.tr#4)"
    )
    assert not is_grounded(evidence, RULES)
