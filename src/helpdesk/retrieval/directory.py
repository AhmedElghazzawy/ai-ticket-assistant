"""Which unit site and which course a question means (docs/decisions/0034).

The classifier writes the official Turkish names; this looks them up in two lists built from the
university's own pages (tools/build_university_index.py). A name that is unknown or could mean
several units gives nothing: another school's timetable would be a wrong answer that looks right."""

import json
import re
import unicodedata
from collections.abc import Callable, Sequence
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from pydantic import BaseModel, ConfigDict

from helpdesk.core.paths import DATA_DIR

UNIVERSITY_DIR = DATA_DIR / "university"
MAX_COURSES = 2
# Words that do not tell two units apart. "Fakültesi" does: there is a "Hukuk Müşavirliği" (legal
# office) but no "Hukuk Fakültesi" (law faculty).
FILLER = {"bolumu", "bolum", "programi", "program", "ve", "bilecik", "seyh", "edebali"}
FILLER |= {"universitesi"}
COURSE_CODE = re.compile(r"\b([a-z]{2,4}) (\d{3})\b")
LONG_WORD = 6  # shorter words must be the same: "bilgi" is not "bilgisayar"
MAX_ENDING = 3  # "mühendislik" and "mühendisliği" are the same word with another ending


class Course(BaseModel):
    """One course of one programme, with the numbers of its page in the course catalogue."""

    model_config = ConfigDict(frozen=True)

    programme_no: str
    programme: str
    unit: str  # the faculty or school
    number: str
    name: str  # with its code: "BM303 Bilgisayar Mimarisi ve Organizasyonu"
    year: str


def words(text: str) -> list[str]:
    """Plain lower-case words, the same for "İŞLEM", "işlem" and "islem"."""
    text = text.replace("İ", "i").replace("I", "i").replace("ı", "i").lower()
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    text = re.sub(r"\bmyo\b", "meslek yuksekokulu", " ".join(re.findall(r"[a-z0-9]+", text)))
    return [w for w in COURSE_CODE.sub(r"\1\2", text).split() if w not in FILLER]


def same_word(a: str, b: str, long_word: int = LONG_WORD, max_ending: int = MAX_ENDING) -> bool:
    if a == b:
        return True
    shared = 0
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        shared += 1
    return shared >= long_word and max(len(a), len(b)) - shared <= max_ending


def near_word(a: str, b: str) -> bool:
    """Also "mimarlığı" for "mimarisi": the model translated an English course name."""
    return same_word(a, b, long_word=5, max_ending=4)


def extra_words(
    asked: list[str],
    own: list[str],
    above: Sequence[str] = (),
    same: Callable[[str, str], bool] = same_word,
) -> int | None:
    """How many words of the `own` name were not asked for; None if an asked word is neither in it
    nor in the name of the faculty or school `above` it. Words above are never counted as extra: the
    same programme at three schools must stay equally close to a question that names no school."""
    if not asked or not all(any(same(a, n) for n in [*own, *above]) for a in asked):
        return None
    return sum(not any(same(a, n) for a in asked) for n in own)


class Programme(NamedTuple):
    own: list[str]  # the words of its name
    above: list[str]  # of its faculty or school
    courses: list[tuple[Course, list[str]]]


def _matches(
    asked: list[str], programmes: list[Programme], same: Callable[[str, str], bool]
) -> list[list[tuple[int, Course]]]:
    """For each programme that has any: its matching courses, each with its extra words."""
    found = []
    for programme in programmes:
        match = [
            (extra, course)
            for course, title in programme.courses
            if (extra := extra_words(asked, title, same=same)) is not None
        ]
        if match:
            found.append(match)
    return found


class Directory:
    def __init__(self, sites: dict[str, str], courses: list[Course]) -> None:
        self.names = sites
        # "Bilgisayar Mühendisliği Bölümü (Mühendislik Fakültesi)": its own name, the unit above it
        split = {slug: name.partition(" (") for slug, name in sites.items()}
        self._sites = [(slug, words(own), words(above)) for slug, (own, _, above) in split.items()]
        self._programmes: dict[str, Programme] = {}
        for course in courses:
            programme = self._programmes.setdefault(
                course.programme_no, Programme(words(course.programme), words(course.unit), [])
            )
            programme.courses.append((course, words(course.name)))

    def sites(self, unit: str) -> list[str]:
        """The one unit site with this name, as a list of one; empty if none or several fit."""
        asked = words(unit)
        fits = {
            slug: extra
            for slug, own, above in self._sites
            if (extra := extra_words(asked, own, above)) is not None
        }
        closest = [slug for slug, extra in fits.items() if extra == min(fits.values())]
        return closest if len(closest) == 1 else []

    def courses(self, name: str, unit: str) -> list[Course]:
        """The courses with this name in ONE programme, the closest name first."""
        programmes = self._programmes_of(unit)
        found = _matches(words(name), programmes, same_word)
        if not found:
            found = _matches(words(name), programmes, near_word)
        if len(found) != 1:
            return []
        return [c for _, c in sorted(found[0], key=lambda pair: pair[0])[:MAX_COURSES]]

    def _programmes_of(self, unit: str) -> list[Programme]:
        """All programmes if no unit is named, else the closest ones: none for an unknown unit."""
        programmes = list(self._programmes.values())
        if not unit.strip():
            return programmes
        fits = [(extra_words(words(unit), p.own, p.above), p) for p in programmes]
        closest = min((extra for extra, _ in fits if extra is not None), default=None)
        return [p for extra, p in fits if extra is not None and extra == closest]


@lru_cache(maxsize=1)
def load_directory(folder: Path = UNIVERSITY_DIR) -> Directory:
    programmes = json.loads((folder / "courses.json").read_text("utf-8"))
    courses = [
        Course(
            programme_no=p["no"],
            programme=p["name"],
            unit=p["unit"],
            number=number,
            name=name,
            year=p["year"],
        )
        for p in programmes
        for number, name in p["courses"]
    ]
    return Directory(json.loads((folder / "sites.json").read_text("utf-8")), courses)
