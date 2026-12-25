"""Read the university site when the documents miss (docs/decisions/0024).

The site has its own search, one per office site (`/<site>/icerikara/<words>`, matched against page
titles). The top pages are read and only their content box is kept. Everything here is untrusted
text: the answer step fences it, the decision checks quotes word for word and never auto-sends it.
A slow or failing site never fails the ticket: it only means no pages."""

import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import quote

import httpx

from helpdesk.core.logs import get_logger
from helpdesk.domain.knowledge import WEB_PREFIX, Chunk
from helpdesk.domain.offices import OfficeId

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
MAX_TERMS = 2  # search words tried, in order, until one finds pages
MAX_PAGES = 2  # pages read: enough for one answer, few requests to a site that is not ours
MAX_PAGE_CHARS = 3000  # a page's text in the prompt; long pages are mostly lists and menus
MAX_BYTES = 2_000_000  # a bigger response is not a normal page: skipped
# The whole site step must fit inside the answer's time budget (ADR 0018): about 2 x 4 s at most.
TIMEOUT = httpx.Timeout(4.0)
BODY_SECONDS = 4.0  # TIMEOUT is per wait; a page that arrives byte by byte would never reach it
SECOND_TERM_BEFORE = 4.0  # seconds: after a slower first search, the second word is not tried
SOURCE = "bilecik.edu.tr (web page, not checked by helpdesk staff)"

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


def result_links(html: str, subsite: str) -> list[tuple[str, str]]:
    """(address, title) of each result page on this office's site, once each, in the site's order.
    Only relative links on this site: never another host, never another office's pages."""
    parser = _Links()
    parser.feed(html)
    found: dict[str, str] = {}
    for href, title in parser.links:
        if href.startswith(f"/{subsite}/Icerik/") and href not in found:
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


class _Content(HTMLParser):
    """The text inside the page's content box (class "icerik-govde"), without scripts."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.depth = 0  # >0: inside the content box
        self.hidden = 0  # >0: inside a script or style
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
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


class SiteSearch:
    """(search words, office) -> up to MAX_PAGES pages as chunks with ids "web#1", "web#2"."""

    def __init__(
        self, client: httpx.Client | None = None, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.clock = clock
        self.client = client or httpx.Client(
            base_url=BASE_URL,
            timeout=TIMEOUT,
            follow_redirects=False,  # a redirect could lead off the university site
            headers={"User-Agent": "BSEU-helpdesk-assistant (student project)"},
        )

    def __call__(self, terms: list[str], office: OfficeId) -> list[Chunk]:
        subsite = SUBSITE_OF[office]
        links: list[tuple[str, str]] = []
        start = self.clock()
        for term in [clean for t in terms if (clean := clean_term(t))][:MAX_TERMS]:
            if links or self.clock() - start > SECOND_TERM_BEFORE:
                break
            links = self._search(subsite, term)
        if not links:
            logger.info("site_searched", site=subsite, found=0, read=0)  # no words
            return []
        top = links[:MAX_PAGES]
        with ThreadPoolExecutor(max_workers=MAX_PAGES) as pool:
            texts = list(pool.map(self._read, [url for url, _ in top]))
        pages = [(url, title, text) for (url, title), text in zip(top, texts, strict=True) if text]
        logger.info("site_searched", site=subsite, found=len(links), read=len(pages))  # no words
        return [
            Chunk(
                id=f"{WEB_PREFIX}{n}",
                doc="web",
                language="tr",
                title=title,
                source=SOURCE,
                url=url,
                text=f"{title}\n{text[:MAX_PAGE_CHARS]}",
            )
            for n, (url, title, text) in enumerate(pages, start=1)
        ]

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
        return content.decode(response.encoding or "utf-8", errors="replace")

    def _search(self, subsite: str, term: str) -> list[tuple[str, str]]:
        html = self._get("POST", f"/{subsite}/icerikara/{quote(term)}")
        return result_links(html, subsite) if html else []

    def _read(self, url: str) -> str:
        html = self._get("GET", url)
        return page_text(html) if html else ""
