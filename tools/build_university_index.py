"""Build the two lists the live site search needs (docs/decisions/0034): the university's unit sites
and the courses of every programme. Public pages only, read once per academic year:

    uv run python tools/build_university_index.py sites
    uv run python tools/build_university_index.py courses     # about 35 minutes, continues if stopped

The course catalogue's robots.txt asks for 10 seconds between requests, so this waits 10 seconds."""

import json
import re
import sys
import time
from html import unescape
from pathlib import Path

import httpx

from helpdesk.core.paths import DATA_DIR

SITE = "https://bilecik.edu.tr"
CATALOGUE = "https://ebs.bilecik.edu.tr"
SITES_PATH = DATA_DIR / "university" / "sites.json"
COURSES_PATH = DATA_DIR / "university" / "courses.json"
SITE_PAUSE = 2.0  # seconds; the main site sets no limit, this is only polite
CATALOGUE_PAUSE = 10.0  # seconds; robots.txt of the catalogue: "Crawl-delay: 10"

ANCHOR = re.compile(r'<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', re.DOTALL)
UNIT = re.compile(r"(?:https?://(?:www\.)?bilecik\.edu\.tr)?/([A-Za-z0-9_-]+)/?")
# Units with departments below them: their own page lists the department sites.
HAS_DEPARTMENTS = re.compile(r"Fakültesi|Yüksekokulu")
NOT_A_UNIT = re.compile(r"(?i)(?:-en|EN)$|^main$")


def plain(html: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


def unit_links(html: str) -> dict[str, str]:
    """site name in the address -> the unit's own name, for every link to a unit site."""
    found: dict[str, str] = {}
    for href, inner in ANCHOR.findall(html):
        match, name = UNIT.fullmatch(unescape(href)), plain(inner)
        if match and len(name) > 2 and not NOT_A_UNIT.search(match[1]):
            found.setdefault(match[1], name)
    return found


def programmes(html: str) -> list[dict[str, str]]:
    """Every programme on the catalogue's list page, with the faculty or school it stands under."""
    found, unit = [], ""
    for heading, number, name in re.findall(
        r'<h4[^>]*>(.*?)</h4>|href="/Program/Bolum\?BolumNo=(\d+)"[^>]*>(.*?)</a>', html, re.DOTALL
    ):
        if number:
            found.append({"no": number, "name": plain(name), "unit": unit})
        else:
            unit = plain(heading)
    return found


def plan_courses(html: str) -> tuple[str, list[list[str]]]:
    """The plan's year and its courses as [course number, "CODE Name"], once each."""
    links = re.findall(
        r'href="/Program/DersBilgileri\?BolumNo=\d+&amp;DersNo=(\d+)&amp;Yil=(\d+)"[^>]*>(.*?)</a>',
        html,
        re.DOTALL,
    )
    courses = {number: plain(name) for number, _, name in links if plain(name)}
    return (links[0][1] if links else ""), [[n, name] for n, name in courses.items()]


def save(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    # One course per line: a small file and a readable diff.
    text = re.sub(r'\[\s+("\d+"),\s+("(?:[^"\\]|\\.)*")\s+\]', r"[\1, \2]", text)
    path.write_text(text + "\n", encoding="utf-8")


def build_sites(client: httpx.Client) -> None:
    sites = unit_links(client.get(SITE + "/").raise_for_status().text)
    for slug in [s for s, name in sites.items() if HAS_DEPARTMENTS.search(name)]:
        time.sleep(SITE_PAUSE)
        page = unit_links(client.get(f"{SITE}/{slug}").raise_for_status().text)
        parent = sites[slug]
        for department, name in page.items():
            if department not in sites:
                sites[department] = f"{name} ({parent})"
    save(SITES_PATH, dict(sorted(sites.items())))
    print(f"{len(sites)} unit sites")


def build_courses(client: httpx.Client) -> None:
    listed = programmes(client.get(f"{CATALOGUE}/Bolumler?BolumAd=Lisans").raise_for_status().text)
    done = json.loads(COURSES_PATH.read_text("utf-8")) if COURSES_PATH.exists() else []
    known = {p["no"] for p in done}
    for programme in [p for p in listed if p["no"] not in known]:
        time.sleep(CATALOGUE_PAUSE)
        try:
            page = client.get(f"{CATALOGUE}/Program/DersPlani?BolumNo={programme['no']}")
            year, courses = plan_courses(page.raise_for_status().text)
        except httpx.HTTPError as error:  # the next run asks for it again
            print(f"{programme['no']} failed: {type(error).__name__}", flush=True)
            continue
        done.append({**programme, "year": year, "courses": courses})
        save(COURSES_PATH, done)
        print(f"{len(done)}/{len(listed)} {programme['name']}: {len(courses)}", flush=True)


if __name__ == "__main__":
    with httpx.Client(
        timeout=30, headers={"User-Agent": "BSEU-helpdesk-assistant (student project)"}
    ) as http:
        {"sites": build_sites, "courses": build_courses}[sys.argv[1]](http)
