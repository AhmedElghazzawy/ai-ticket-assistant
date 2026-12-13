"""Tests for the contact-fact check: every link, e-mail address and phone number the AI writes must
come from the retrieved rules. No AI calls, only hand-made text in the documents' real formats."""

from helpdesk.domain.facts import unverified_facts

RULES = [
    "Log in at portal.bilecik.edu.tr with your username and password.",
    "Fee questions: ogrenciisleri@bilecik.edu.tr or 0228 214 26 05.",
    "Course materials are on https://ders.bilecik.edu.tr/ during the semester.",
]


def test_text_without_contact_facts_passes() -> None:
    # Numbers, years, articles and grades are not contact facts: a calculated GPA is never in a rule.
    text = (
        "With a GPA of 2,00 you may take 36 ECTS in 2025-2026 (Article 4.2). Your average is 2.87."
    )
    assert unverified_facts(text, RULES) == []


def test_a_link_from_the_rules_passes_in_any_spelling() -> None:
    text = "Go to https://www.portal.bilecik.edu.tr/ or ders.bilecik.edu.tr."
    assert unverified_facts(text, RULES) == []


def test_a_link_followed_by_a_turkish_suffix_passes() -> None:
    assert unverified_facts("portal.bilecik.edu.tr'ye giriş yapın.", RULES) == []


def test_an_invented_link_is_caught() -> None:
    # Reported as written in the reply, so a person can find it there.
    assert unverified_facts("Apply at https://basvuru.bilecik.edu.tr now.", RULES) == [
        "https://basvuru.bilecik.edu.tr"
    ]


def test_a_link_with_an_invented_page_is_caught() -> None:
    # The site is real, the page is not: the student would land on an error or the wrong form.
    assert unverified_facts("Reset it at portal.bilecik.edu.tr/reset.", RULES) == [
        "portal.bilecik.edu.tr/reset"
    ]


def test_an_e_mail_from_the_rules_passes_in_any_case() -> None:
    assert unverified_facts("Write to OgrenciIsleri@Bilecik.edu.tr.", RULES) == []


def test_an_invented_e_mail_is_caught_once() -> None:
    # Its domain is real, so it must not also count as a link.
    assert unverified_facts("Write to harc@bilecik.edu.tr.", RULES) == ["harc@bilecik.edu.tr"]


def test_an_e_mail_hidden_inside_a_real_one_is_caught() -> None:
    # "isleri@..." is inside "ogrenciisleri@...": whole addresses are compared, not substrings.
    assert unverified_facts("Write to isleri@bilecik.edu.tr.", RULES) == ["isleri@bilecik.edu.tr"]


def test_a_phone_number_from_the_rules_passes_in_any_format() -> None:
    assert unverified_facts("Call +90 (228) 214-26-05.", RULES) == []


def test_an_invented_phone_number_is_caught() -> None:
    assert unverified_facts("Call 0228 214 11 11.", RULES) == ["0228 214 11 11"]
