"""Tests for finding a unit's site and a course by name (docs/decisions/0034)."""

import pytest

from helpdesk.retrieval.directory import Course, Directory

SITES = {
    "muhendislik": "Mühendislik Fakültesi",
    "bilgisayar": "Bilgisayar Mühendisliği Bölümü (Mühendislik Fakültesi)",
    "makine": "Makine Mühendisliği Bölümü (Mühendislik Fakültesi)",
    "myo-bilgisayarprogramciligi": "Bilgisayar Programcılığı (Meslek Yüksekokulu)",
    "sogut-bilgisayarprogramciligi": "Bilgisayar Programcılığı (Söğüt Meslek Yüksekokulu)",
    "pazaryeri-bilgisayarprogramciligi": "Bilgisayar Programcılığı (Pazaryeri Meslek Yüksekokulu)",
    "bilgiislem": "Bilgi İşlem Daire Başkanlığı",
    "uluslararasiiliskiler": "ULUSLARARASI İLİŞKİLER (İktisadi ve İdari Bilimler Fakültesi)",
}


def course(number: str, name: str, programme: str = "Bilgisayar Mühendisliği") -> Course:
    return Course(
        programme_no=programme,
        programme=programme,
        unit="Mühendislik Fakültesi",
        number=number,
        name=name,
        year="2026",
    )


COURSES = [
    course("1", "FIZ101 Fizik I"),
    course("2", "FIZ102 Fizik II"),
    course("3", "BM303 Bilgisayar Mimarisi ve Organizasyonu"),
    course("4", "BM407 İleri Bilgisayar Mimarisi"),
    course("5", "FIZ101 Fizik I", "Makine Mühendisliği"),
    course("6", "FIZ101 Fizik I", "Biyomühendislik"),
]
DIRECTORY = Directory(SITES, COURSES)


@pytest.mark.parametrize(
    ("unit", "expected"),
    [
        ("Bilgisayar Mühendisliği", ["bilgisayar"]),
        ("bilgisayar mühendisliği bölümü", ["bilgisayar"]),
        ("BİLGİSAYAR MÜHENDİSLİĞİ", ["bilgisayar"]),
        ("Mühendislik Fakültesi", ["muhendislik"]),  # not its departments
        ("Uluslararası İlişkiler", ["uluslararasiiliskiler"]),
        ("Bilgi İşlem", ["bilgiislem"]),
        ("Söğüt MYO Bilgisayar Programcılığı", ["sogut-bilgisayarprogramciligi"]),
        ("Hukuk Fakültesi", []),  # the university has none: never a guess
        ("Bölümü", []),
        ("", []),
    ],
)
def test_a_unit_is_found_by_its_official_name(unit: str, expected: list[str]) -> None:
    assert DIRECTORY.sites(unit) == expected


def test_a_programme_at_three_schools_gives_no_site_without_the_school() -> None:
    # Another school's timetable would be a wrong answer that looks right.
    assert DIRECTORY.sites("Bilgisayar Programcılığı") == []


@pytest.mark.parametrize(
    ("name", "unit", "expected"),
    [
        ("Bilgisayar Mimarisi", "Bilgisayar Mühendisliği", ["3", "4"]),  # the closer name first
        ("BM303", "", ["3"]),
        ("bm 303", "", ["3"]),
        ("Fizik I", "Bilgisayar Mühendisliği", ["1"]),
        ("Fizik", "Bilgisayar Mühendisliği", ["1", "2"]),
        ("Fizik I", "", []),  # three programmes have it: which one is not known
        ("Fizik I", "Mühendislik Fakültesi", []),  # still three programmes
        ("Fizik I", "Hukuk Fakültesi", []),  # an unknown unit is not "any unit"
        ("Osmanlı Tarihi", "Bilgisayar Mühendisliği", []),
        ("", "Bilgisayar Mühendisliği", []),
    ],
)
def test_a_course_is_found_in_its_programme(name: str, unit: str, expected: list[str]) -> None:
    assert [c.number for c in DIRECTORY.courses(name, unit)] == expected
