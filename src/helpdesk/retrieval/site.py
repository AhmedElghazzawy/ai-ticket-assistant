"""Read the university's sites when the documents miss (docs/decisions/0024, 0034).

Every unit has its own site with its own search (`/<site>/icerikara/<words>`, matched against page
titles). The site of the department the question names, the responsible office's and the main site
are searched at the same time; the top pages are read and only their content box is kept. For a
question about a course its page in the course catalogue is read. Everything here is untrusted
text: the answer step fences it, the decision checks quotes word for word and never auto-sends it.
A slow or failing site never fails the ticket: it only means no pages."""

import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html import unescape
from html.parser import HTMLParser
from threading import Lock
from urllib.parse import quote, unquote, urljoin, urlsplit

import httpx

from helpdesk.core.logs import get_logger
from helpdesk.domain.knowledge import WEB_PREFIX, Chunk, SiteQuery
from helpdesk.domain.offices import OfficeId
from helpdesk.retrieval.directory import Course, Directory, load_directory, words

logger = get_logger(__name__)

BASE_URL = "https://bilecik.edu.tr"
# Each office's own site; the fees office and the duty staff are part of Student Affairs.
SUBSITE_OF: dict[OfficeId, str] = {
    "it": "bilgiislem",
    "student_affairs": "ogrenciisleri",
    "fees": "ogrenciisleri",
    "sks": "sks",
    "duty": "ogrenciisleri",
}
MAIN_SITE = "main"  # the academic calendar, announcements, regulations
MAX_TERMS = 2  # search words tried, in order, until one finds pages
MAX_PAGES = 3  # pages read: enough for one answer, few requests to a site that is not ours
FIRST_SITE_PAGES = 2  # of them from the closest site; one from each other site
MAX_PAGE_CHARS = 3000  # a page's text in the prompt; long pages are mostly lists and menus
MAX_BYTES = 2_000_000  # a bigger response is not a normal page: skipped
# The whole site step must fit inside the answer's time budget (ADR 0018): at most about 10 s: 2 s, then a
# second search and the pages with 4 s each.
TIMEOUT = httpx.Timeout(4.0)
BODY_SECONDS = 4.0  # TIMEOUT is per wait; a page that arrives byte by byte would never reach it
SECOND_TERM_BEFORE = 2.0  # seconds: after a slower first search, the second word is not tried
SOURCE = "bilecik.edu.tr (web page, not checked by helpdesk staff)"

CATALOGUE_URL = "https://ebs.bilecik.edu.tr"
CATALOGUE_SOURCE = "ebs.bilecik.edu.tr (course catalogue, not checked by helpdesk staff)"
# Its robots.txt (2026-12-30) asks every program for this pause: bots had overloaded the server.
CATALOGUE_PAUSE = 10.0  # seconds
UNREAD_COURSE_PAGE = "Dersi veren öğretim elemanı, kredisi ve içeriği bu sayfada yazar"
CATALOGUE_MEMORY = 500  # course pages kept, so a popular course is read once

TERM_CHARS = re.compile(r"[^\w\s-]")


def clean_term(term: str) -> str:
    """The model wrote the words: letters, digits, spaces and hyphens only, so they cannot change
    the address (no "/" or ".."), and short."""
    return " ".join(TERM_CHARS.sub(" ", term).split())[:40]


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href, self._text = dict(attrs).get("href") or "", []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


def climbs(href: str) -> bool:
    """The address has a ".." step, plain or encoded (also twice): it could leave the unit's pages."""
    return ".." in re.split(r"[/\\]", unquote(unquote(href)))


def result_links(html: str, subsite: str) -> list[tuple[str, str]]:
    """(address, title) of each result page on this office's site, once each, in the site's order.
    Only relative links on this site: never another host, never another office's pages."""
    parser = _Links()
    parser.feed(html)
    found: dict[str, str] = {}
    for href, title in parser.links:
        inside = href.startswith(f"/{subsite}/Icerik/") and not climbs(href)
        if inside and href not in found:
            found[href] = title
    return [(BASE_URL + href, title) for href, title in found.items()]


# Elements with no end tag: they must not change the depth count.
VOID = {
    "area",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "track",
    "wbr",
}
BLOCK = {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "table", "ul", "ol"}


def file_address(href: str) -> str:
    """The full address of a file on the university's site ("" for any other link): a timetable or
    the academic calendar is often only a file, and the page's own text says "click here"."""
    try:
        parts = urlsplit(urljoin(BASE_URL, href.strip()))
    except ValueError:  # a broken address on the page
        return ""
    official = parts.hostname in ("bilecik.edu.tr", "www.bilecik.edu.tr")
    if not official or not parts.path.startswith("/dosya/"):
        return ""
    # The site answers with and without "www."; one form, as in our page addresses, is copied right.
    return BASE_URL + quote(parts.path, safe="/%")


class _Content(HTMLParser):
    """The text inside the page's content box (class "icerik-govde"), without scripts."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.depth = 0  # >0: inside the content box
        self.hidden = 0  # >0: inside a script or style
        self.parts: list[str] = []
        self.file = ""  # the address of the file link that is open

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a" and self.depth:
            self.file = file_address(dict(attrs).get("href") or "")
        if tag == "br" and self.depth:
            self.parts.append("\n")
        if tag in VOID:
            return
        if self.depth:
            self.depth += 1
        elif "icerik-govde" in (dict(attrs).get("class") or "").split():
            self.depth = 1
        if self.depth and tag in ("script", "style"):
            self.hidden += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID or not self.depth:
            return
        if tag in ("script", "style") and self.hidden:
            self.hidden -= 1
        if tag == "a" and self.file:
            self.parts.append(f" ({self.file})")
            self.file = ""
        if tag in BLOCK:
            self.parts.append("\n")
        self.depth -= 1

    def handle_data(self, data: str) -> None:
        if self.depth and not self.hidden:
            self.parts.append(data)


def page_text(html: str) -> str:
    """The readable text of one content page, one block per line; "" if it has no content box."""
    parser = _Content()
    parser.feed(html)
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line)


def is_past(title: str, today: date) -> bool:
    """The title names a year, and all it names are before the running academic year (from August)."""
    start = today.year if today.month >= 8 else today.year - 1
    years = [int(year) for year in re.findall(r"\b20\d\d\b", title.replace("_", " "))]
    # "2025-2026" ended when 2026-2027 began; a single "2026" may be this autumn.
    return bool(years) and max(years) < start + (len(years) > 1)


def best_first(found: list[tuple[str, str]], term: str, today: date) -> list[tuple[str, str]]:
    """Past years last; the title that is exactly the searched words first ("Çalışma Saatleri"
    before the hours of one holiday); else the site's own order. Not the shortest title: many pages
    are questions, and "Diplomamı kaybettim, ne yapmam gerekir?" answers better than "Diploma Eki"."""
    asked = words(term)

    def key(page: tuple[str, str]) -> tuple[bool, bool]:
        title = re.sub(r"\b20\d\d\b", " ", page[1])
        return is_past(page[1], today), words(title) != asked

    return sorted(found, key=key)


def top_pages(
    sites: list[str], links: list[list[tuple[str, str]]], today: date
) -> list[tuple[str, str, str]]:
    """(site, address, title), at most MAX_PAGES: the first results of the closest site that has
    any, then one of each other site. Pages of past years only fill places that stay empty."""
    top: list[tuple[str, str, str]] = []
    for past in (False, True):
        for site, found in zip(sites, links, strict=True):
            fits = [(site, url, title) for url, title in found if is_past(title, today) is past]
            top += fits[: 1 if top else FIRST_SITE_PAGES]
    return top[:MAX_PAGES]


# The page's labels -> what the answer reads. At least three words each: a shorter quote proves
# nothing (domain/grounding.py), and "Prof. Dr. Ada Örnek" alone would be too short. All begin the
# same way: with mixed beginnings the model copied one label's beginning to another.
CATALOGUE_LABELS = {
    "Derece Seviye": "Bu dersin derecesi ve türü",
    "Dersin Verilişi": "Bu dersin veriliş biçimi",
    "EBS Koordinatörü": "Bu dersin EBS koordinatörü",
    "Ders Veren": "Bu dersi veren öğretim elemanı",
    "Amaç": "Bu dersin amacı",
    "Ders İçeriği": "Bu dersin içeriği",
}
HOURS_AND_CREDITS = re.compile(r"<td[^>]*>\s*(\d+ \+ \d+)\s*</td>\s*<td[^>]*>\s*([\d,.]+)\s*</td>")


def catalogue_text(html: str) -> str:
    """The course page's tables, one sentence per line: who teaches it, hours, credits, content.
    Sentences, because a model may quote some lines without their breaks, and the quote check
    compares sentence by sentence."""
    term = re.search(r"\((20\d\d - 20\d\d / \d+\. Yarıyıl)\)", unescape(html))
    lines = [f"Bu dersin yılı ve yarıyılı: {term[1]}"] if term else []
    if hours := HOURS_AND_CREDITS.search(html):
        lines.append(f"Bu dersin haftalık saati (teori + uygulama): {hours[1]}")
        lines.append(f"Bu dersin AKTS kredisi: {hours[2]}")
    for label, value in re.findall(r"<td[^>]*>([^<]+)</td>\s*<td[^>]*>(.*?)</td>", html, re.DOTALL):
        name, text = _plain(label), _plain(value)
        if name == "Ders Veren" and not text:  # else the model could take the coordinator for it
            text = "bu sayfada henüz yazmıyor"
        if name in CATALOGUE_LABELS and text:
            lines.append(f"{CATALOGUE_LABELS[name]}: {text}")
    return "\n".join(line.rstrip(". ") + "." for line in lines)


def _plain(html: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


class Catalogue:
    """Course pages, asked for at most once in CATALOGUE_PAUSE seconds by one process (the live
    app is one process with one SiteSearch; a second one would need a shared limit). A student never waits for the pause: without the page they still get its address."""

    def __init__(self, read: Callable[[str], str | None], clock: Callable[[], float]) -> None:
        self.read, self.clock = read, clock
        self.pages: dict[str, str] = {}
        self.lock = Lock()  # several students at the same time
        self.last: float | None = None

    def text(self, url: str) -> str:
        with self.lock:
            if url in self.pages:
                return self.pages[url]
            now = self.clock()
            if self.last is not None and now - self.last < CATALOGUE_PAUSE:
                return ""
            self.last = now
        text = catalogue_text(self.read(url) or "")
        if text:
            with self.lock:
                if len(self.pages) >= CATALOGUE_MEMORY:
                    self.pages.pop(next(iter(self.pages)))  # the oldest
                self.pages[url] = text
        return text


class SiteSearch:
    """What to look for -> a few pages as chunks with ids "web#1", "web#2", ..."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        directory: Directory | None = None,
        clock: Callable[[], float] = time.monotonic,
        today: Callable[[], date] = date.today,
    ) -> None:
        self.clock, self.today = clock, today
        self.directory = directory or load_directory()
        self.catalogue = Catalogue(lambda url: self._get("GET", url), clock)
        self.client = client or httpx.Client(
            base_url=BASE_URL,
            timeout=TIMEOUT,
            follow_redirects=False,  # a redirect could lead off the university site
            headers={"User-Agent": "BSEU-helpdesk-assistant (student project)"},
        )

    def __call__(self, query: SiteQuery) -> list[Chunk]:
        terms = [clean for term in query.terms if (clean := clean_term(term))][:MAX_TERMS]
        courses = self.directory.courses(query.course, query.unit)
        with ThreadPoolExecutor(max_workers=2) as pool:
            course_pages = pool.submit(lambda: [self._course(course) for course in courses])
            pages = pool.submit(self._unit_pages, terms, query)
            found = course_pages.result() + pages.result()
        return [
            Chunk(
                id=f"{WEB_PREFIX}{n}",
                doc="web",
                language="tr",
                title=title,
                source=source,
                url=url,
                text=f"{title}\n{text[:MAX_PAGE_CHARS]}",
            )
            for n, (source, url, title, text) in enumerate(found, start=1)
        ]

    def _course(self, course: Course) -> tuple[str, str, str, str]:
        numbers = f"BolumNo={course.programme_no}&DersNo={course.number}&Yil={course.year}"
        url = f"{CATALOGUE_URL}/Program/DersBilgileri?{numbers}"
        details = self.catalogue.text(url) or f"{UNREAD_COURSE_PAGE}: {url}"
        text = f"Bu dersin programı: {course.programme} ({course.unit}).\n{details}"
        return CATALOGUE_SOURCE, url, course.name, text

    def _unit_pages(self, terms: list[str], query: SiteQuery) -> list[tuple[str, str, str, str]]:
        """The top pages of the named unit's site, the office's and the main site, in this order."""
        if not terms:
            return []
        named = self.directory.sites(query.unit)
        sites = list(dict.fromkeys([*named, SUBSITE_OF[query.office], MAIN_SITE]))
        with ThreadPoolExecutor(max_workers=len(sites)) as pool:
            links = list(pool.map(lambda site: self._first_results(site, terms), sites))
        top = top_pages(sites, links, self.today())
        with ThreadPoolExecutor(max_workers=MAX_PAGES) as pool:
            texts = list(pool.map(lambda page: self._read(page[1]), top))
        pages = []
        for (site, url, title), text in zip(top, texts, strict=True):
            if text:
                # The unit's name: "Ders Programı" alone does not say whose timetable it is.
                label = f"{title} - {self.directory.names[site]}" if site in named else title
                pages.append((SOURCE, url, label, text))
        logger.info("site_searched", sites=sites, found=len(top), read=len(pages))  # no words
        return pages

    def _get(self, method: str, url: str) -> str | None:
        try:
            # The site's search answers 411 to a POST without a length: send an empty body.
            body = b"" if method == "POST" else None
            with self.client.stream(method, url, content=body) as response:
                response.raise_for_status()
                return self._text(response)
        # InvalidURL: a broken link on a page, e.g. with a line break in it (not an HTTPError).
        except (httpx.HTTPError, httpx.InvalidURL) as error:
            logger.warning("site_request_failed", error_type=type(error).__name__)
            return None

    def _text(self, response: httpx.Response) -> str | None:
        """The page, or None as soon as it is too big or too slow: read piece by piece, so the rest
        of such a page is never waited for or held in memory."""
        content = bytearray()
        start = self.clock()
        for piece in response.iter_bytes():
            content += piece
            if len(content) > MAX_BYTES:
                logger.warning("site_page_too_big", size=len(content))
                return None
            if self.clock() - start > BODY_SECONDS:
                logger.warning("site_page_too_slow", size=len(content))
                return None
        try:
            return content.decode(response.encoding or "utf-8", errors="replace")
        except LookupError:  # a character set that is not for text
            return content.decode("utf-8", errors="replace")

    def _first_results(self, subsite: str, terms: list[str]) -> list[tuple[str, str]]:
        start = self.clock()
        for term in terms:
            if self.clock() - start > SECOND_TERM_BEFORE:
                break
            if links := self._search(subsite, term):
                return best_first(links, term, self.today())
        return []

    def _search(self, subsite: str, term: str) -> list[tuple[str, str]]:
        html = self._get("POST", f"/{subsite}/icerikara/{quote(term)}")
        return result_links(html, subsite) if html else []

    def _read(self, url: str) -> str:
        html = self._get("GET", url)
        return page_text(html) if html else ""
