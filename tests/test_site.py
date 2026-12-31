"""Tests for reading the university site (docs/decisions/0024): a fake site, never the real one."""

from collections.abc import Callable, Iterator
from datetime import date

import httpx
import pytest
from structlog.testing import capture_logs

from helpdesk.domain.grounding import is_grounded
from helpdesk.domain.knowledge import SiteQuery
from helpdesk.domain.offices import OfficeId
from helpdesk.retrieval import site
from helpdesk.retrieval.directory import Course, Directory
from helpdesk.retrieval.site import (
    SiteSearch,
    best_first,
    catalogue_text,
    is_past,
    page_text,
    result_links,
    top_pages,
)

RESULTS = """<div class="arama-sonuc-tablo">
<a href="#">« Previous</a>
<a href="/ogrenciisleri/Icerik/Yatay_Gecis_Kayit_Silme">Yatay geçiş ile kayıt silme</a>
<a href="/ogrenciisleri/Icerik/Yatay_Gecis_Kayit_Silme">07 Şubat 2024</a>
<a href="/ogrenciisleri/Icerik/Yatay_Gecis_Basvuru">Yatay geçiş ile başvuru işlemleri</a>
<a href="https://evil.example.com/ogrenciisleri/Icerik/x">Fake page</a>
<a href="/sks/Icerik/Burs">Another office's page</a>
<a href="/ogrenciisleri/Icerik/Ucuncu">Yatay geçiş ile ilgili eski duyuru</a>
</div>"""

PAGE = """<html><head><title>Öğrenci İşleri</title><script>var x = "menu";</script></head><body>
<nav>Hakkımızda Misyon Vizyon</nav>
<div class="col icerik-govde"><p>Yatay geçiş yaptığınız Üniversite <b>resmi yazıyı</b>
iletir.</p><script>alert("no")</script><br><p>Kayıt silme işlemleriniz başlatılacaktır.</p></div>
<footer>Adres ve telefon</footer></body></html>"""


def test_results_keep_only_this_offices_pages_once_each() -> None:
    assert result_links(RESULTS, "ogrenciisleri") == [
        (
            "https://bilecik.edu.tr/ogrenciisleri/Icerik/Yatay_Gecis_Kayit_Silme",
            "Yatay geçiş ile kayıt silme",
        ),
        (
            "https://bilecik.edu.tr/ogrenciisleri/Icerik/Yatay_Gecis_Basvuru",
            "Yatay geçiş ile başvuru işlemleri",
        ),
        (
            "https://bilecik.edu.tr/ogrenciisleri/Icerik/Ucuncu",
            "Yatay geçiş ile ilgili eski duyuru",
        ),
    ]


def test_page_text_is_only_the_content_box() -> None:
    text = page_text(PAGE)
    assert "Kayıt silme işlemleriniz başlatılacaktır." in text
    assert "resmi yazıyı iletir." in " ".join(text.split())  # inline tags do not split a sentence
    assert "Misyon" not in text and "telefon" not in text  # menus and footer are not the answer
    assert "alert" not in text and "menu" not in text  # scripts never


def test_a_page_without_a_content_box_gives_no_text() -> None:
    assert page_text("<html><body><p>Only a menu</p></body></html>") == ""


def fake_site(handler: httpx.MockTransport) -> SiteSearch:
    return SiteSearch(httpx.Client(transport=handler, base_url=site.BASE_URL), Directory({}, []))


def ask(terms: list[str], office: OfficeId, unit: str = "", course: str = "") -> SiteQuery:
    return SiteQuery(terms=terms, office=office, unit=unit, course=course)


def serving(results: str = RESULTS, page: str = PAGE) -> tuple[httpx.MockTransport, list[str]]:
    seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(f"{request.method} {request.url.path}")
        if "/icerikara/" in request.url.path:
            return httpx.Response(200, text=results)
        return httpx.Response(200, text=page)

    return httpx.MockTransport(handle), seen


def test_found_pages_become_chunks_with_web_ids() -> None:
    transport, seen = serving()
    chunks = fake_site(transport)(ask(["yatay geçiş"], "student_affairs"))
    assert [c.id for c in chunks] == ["web#1", "web#2"]  # the top pages only
    assert chunks[0].url == "https://bilecik.edu.tr/ogrenciisleri/Icerik/Yatay_Gecis_Kayit_Silme"
    assert chunks[0].text.startswith("Yatay geçiş ile kayıt silme\n")  # the heading the page shows
    assert "Kayıt silme işlemleriniz başlatılacaktır." in chunks[0].text
    assert "POST /ogrenciisleri/icerikara/yatay geçiş" in seen


def test_the_next_search_word_is_tried_when_the_first_finds_nothing() -> None:
    calls: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path.endswith("/icerikara/hic"):
            return httpx.Response(200, text="<p>Sonuç yok</p>")
        return httpx.Response(200, text=RESULTS if "icerikara" in request.url.path else PAGE)

    chunks = fake_site(httpx.MockTransport(handle))(ask(["hic", "yatay"], "fees"))
    student_affairs = [c for c in calls if c.startswith("/ogrenciisleri/icerikara")]
    assert student_affairs == ["/ogrenciisleri/icerikara/hic", "/ogrenciisleri/icerikara/yatay"]
    assert len(chunks) == 2


def test_a_search_that_finds_nothing_is_logged_too() -> None:
    # Without this, "no page" in an eval could mean no search words or nothing found (2026-12-11).
    transport, _ = serving(results="<p>Sonuç yok</p>")
    with capture_logs() as logs:
        assert fake_site(transport)(ask(["vpn"], "it")) == []
    assert logs == [
        {
            "event": "site_searched",
            "sites": ["bilgiislem", "main"],
            "found": 0,
            "read": 0,
            "log_level": "info",
            "module": "helpdesk.retrieval.site",
        }
    ]  # never the search words


def test_no_search_words_means_no_request() -> None:
    transport, seen = serving()
    assert fake_site(transport)(ask([], "it")) == []
    assert seen == []


@pytest.mark.parametrize(
    "failure",
    [httpx.ConnectTimeout("slow"), httpx.ConnectError("down"), httpx.Response(500)],
)
def test_a_site_failure_means_no_pages_never_a_failed_ticket(
    failure: Exception | httpx.Response,
) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if isinstance(failure, httpx.Response):
            return failure
        raise failure

    assert fake_site(httpx.MockTransport(handle))(ask(["yatay geçiş"], "student_affairs")) == []


def test_a_page_that_fails_is_skipped_and_the_other_is_kept() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if "icerikara" in request.url.path:
            return httpx.Response(200, text=RESULTS)
        if request.url.path.endswith("Kayit_Silme"):
            return httpx.Response(404)
        return httpx.Response(200, text=PAGE)

    chunks = fake_site(httpx.MockTransport(handle))(ask(["yatay"], "student_affairs"))
    assert [c.url.rsplit("/", 1)[1] for c in chunks] == ["Yatay_Gecis_Basvuru"]
    assert [c.id for c in chunks] == ["web#1"]


class Body(httpx.SyncByteStream):
    """A response body that arrives in pieces; `sent` counts the pieces that were really read."""

    def __init__(self, piece: bytes, pieces: int, on_piece: Callable[[], None] = lambda: None):
        self.piece, self.pieces, self.on_piece = piece, pieces, on_piece
        self.sent = 0

    def __iter__(self) -> Iterator[bytes]:
        for _ in range(self.pieces):
            self.on_piece()
            self.sent += 1
            yield self.piece


def only_student_affairs(body: Body) -> httpx.MockTransport:
    """The main site is searched at the same time; here it answers nothing."""

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/ogrenciisleri/"):
            return httpx.Response(200, stream=body)
        return httpx.Response(404)

    return httpx.MockTransport(handle)


def test_a_too_big_page_is_not_read_to_its_end() -> None:
    # The size was checked after the download: 200 MB were already in memory (2026-12-24).
    body = Body(b"a" * 500_000, pieces=100)
    transport = only_student_affairs(body)
    assert fake_site(transport)(ask(["yatay"], "student_affairs")) == []
    assert body.sent * len(body.piece) <= site.MAX_BYTES + len(body.piece)


def test_a_page_that_arrives_too_slowly_is_given_up() -> None:
    # The 4 s limit is per wait: a server that sends one byte every 2 s never reached it.
    now = [0.0]

    def two_seconds() -> None:
        now[0] += 2.0

    body = Body(b"x", pieces=100, on_piece=two_seconds)
    transport = only_student_affairs(body)
    client = httpx.Client(transport=transport, base_url=site.BASE_URL)
    assert (
        SiteSearch(client, Directory({}, []), clock=lambda: now[0])(
            ask(["yatay"], "student_affairs")
        )
        == []
    )
    assert now[0] <= site.BODY_SECONDS + 2.0


def test_a_broken_link_in_the_results_is_skipped() -> None:
    # An address with a line break in it raised an error that failed the student's whole ticket.
    broken = '<a href="/ogrenciisleri/Icerik/a\nb">Bozuk</a>' + RESULTS
    transport, _ = serving(results=broken)
    chunks = fake_site(transport)(ask(["yatay"], "student_affairs"))
    assert [c.title for c in chunks] == ["Yatay geçiş ile kayıt silme"]


@pytest.mark.parametrize("charset", ["utf-8", "iso-8859-9"])
def test_a_page_is_read_in_its_own_character_set(charset: str) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        html = RESULTS if "icerikara" in request.url.path else PAGE
        headers = {"Content-Type": f"text/html; charset={charset}"}
        return httpx.Response(200, content=html.encode(charset, "ignore"), headers=headers)

    chunks = fake_site(httpx.MockTransport(handle))(ask(["yatay"], "student_affairs"))
    assert "Kayıt silme işlemleriniz başlatılacaktır." in chunks[0].text


def test_long_pages_are_cut() -> None:
    long_page = PAGE.replace("Kayıt silme", "Uzun metin. " * 2000 + "Kayıt silme")
    transport, _ = serving(page=long_page)
    chunks = fake_site(transport)(ask(["yatay"], "student_affairs"))
    assert len(chunks[0].text) <= site.MAX_PAGE_CHARS + 200


def test_search_words_are_cleaned_before_the_request() -> None:
    # They come from the model: no slashes or dots that change the address, and a sane length.
    transport, seen = serving()
    fake_site(transport)(ask(["../../admin", "  "], "sks"))
    assert "POST /sks/icerikara/admin" in seen
    assert all("/../" not in path for path in seen)


def test_every_office_has_a_site_to_search() -> None:
    from typing import get_args

    from helpdesk.domain.offices import OfficeId

    assert set(site.SUBSITE_OF) == set(get_args(OfficeId))


def test_a_slow_first_search_skips_the_second_word() -> None:
    # The student is waiting: one slow search is enough time spent on the site (docs/decisions/0024).
    now = [0.0]
    calls: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        now[0] += site.SECOND_TERM_BEFORE + 0.5  # this search took too long
        return httpx.Response(200, text="<p>Sonuç yok</p>")

    client = httpx.Client(transport=httpx.MockTransport(handle), base_url=site.BASE_URL)
    assert (
        SiteSearch(client, Directory({}, []), clock=lambda: now[0])(ask(["hic", "yatay"], "fees"))
        == []
    )
    assert all(call.endswith("/icerikara/hic") for call in calls)


# The wider search (docs/decisions/0034): the department's own site, the main site, the catalogue.
COURSE = Course(
    programme_no="188",
    programme="Bilgisayar Mühendisliği",
    unit="Mühendislik Fakültesi",
    number="5174",
    name="BM303 Bilgisayar Mimarisi ve Organizasyonu",
    year="2026",
)
CATALOGUE_PAGE = """<h3>BM303</h3><small>(2026 - 2027 / 5. Yar&#305;y&#305;l)</small><nav><table><tr><td>Menü</td><td>Program</td></tr></table></nav>
<table><tr><td>Derece Seviye</td><td>Lisans - Zorunlu - Türkçe</td></tr>
<tr><td class="">Ders Veren</td><td><span class="p-3">Dr. &#214;ğr. &#220;yesi Ada ÖRNEK </span></td></tr>
<tr><td>Ama&#231;</td><td><p>Bilgisayarın yapısını anlatmak.</p></td></tr></table>"""


def results_for(slug: str, *names: str) -> str:
    return "".join(f'<a href="/{slug}/Icerik/{name}">{name}</a>' for name in names)


def wide_site(clock: Callable[[], float] = lambda: 0.0) -> tuple[SiteSearch, list[str]]:
    """Every unit site answers with three pages of its own, the catalogue with one course page."""
    seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(f"{request.url.host}{request.url.path}")
        if request.url.host == "ebs.bilecik.edu.tr":
            return httpx.Response(200, text=CATALOGUE_PAGE)
        if "/icerikara/" in request.url.path:
            slug = request.url.path.split("/")[1]
            return httpx.Response(200, text=results_for(slug, "Bir", "Iki", "Uc"))
        return httpx.Response(200, text=PAGE)

    directory = Directory(
        {"bilgisayar": "Bilgisayar Mühendisliği Bölümü (Mühendislik Fakültesi)"}, [COURSE]
    )
    client = httpx.Client(transport=httpx.MockTransport(handle), base_url=site.BASE_URL)
    return SiteSearch(client, directory, clock=clock), seen


def test_the_department_the_student_names_is_searched_first() -> None:
    # Live ticket #312: only the central office's site was ever searched, never a department's.
    search, seen = wide_site()
    chunks = search(ask(["ders programı"], "student_affairs", unit="Bilgisayar Mühendisliği"))
    searched = {path.split("/")[1] for path in seen if "/icerikara/" in path}
    assert searched == {"bilgisayar", "ogrenciisleri", "main"}
    assert [c.url.split("/")[3] for c in chunks] == ["bilgisayar", "bilgisayar", "ogrenciisleri"]
    assert chunks[0].title == "Bir - Bilgisayar Mühendisliği Bölümü (Mühendislik Fakültesi)"
    assert len(chunks) <= site.MAX_PAGES


def test_a_question_about_a_course_reads_its_catalogue_page() -> None:
    search, _ = wide_site()
    chunks = search(ask([], "student_affairs", "Bilgisayar Mühendisliği", "Bilgisayar Mimarisi"))
    assert [c.id for c in chunks] == ["web#1"]
    assert "Bu dersi veren öğretim elemanı: Dr. Öğr. Üyesi Ada ÖRNEK." in chunks[0].text
    assert (
        "Bu dersin yılı ve yarıyılı: 2026 - 2027 / 5. Yarıyıl." in chunks[0].text
    )  # else the model guesses it
    assert "Bu dersin programı: Bilgisayar Mühendisliği (Mühendislik Fakültesi)." in chunks[0].text
    assert chunks[0].url == (
        "https://ebs.bilecik.edu.tr/Program/DersBilgileri?BolumNo=188&DersNo=5174&Yil=2026"
    )


def test_the_catalogue_is_asked_at_most_once_in_ten_seconds() -> None:
    # Its robots.txt asks for this pause: bots overloaded the server in December 2026.
    now = [100.0]
    search, seen = wide_site(clock=lambda: now[0])
    query = ask([], "student_affairs", "Bilgisayar Mühendisliği", "Bilgisayar Mimarisi")
    search.catalogue.pages.clear()
    search(query)
    search.catalogue.pages.clear()  # the same page again, as if it were another course
    now[0] += site.CATALOGUE_PAUSE - 1
    chunks = search(query)
    assert len([path for path in seen if path.startswith("ebs.")]) == 1
    # Without the page the student still gets the course and the address of its page.
    assert "BM303 Bilgisayar Mimarisi ve Organizasyonu" in chunks[0].text
    assert "Dersi veren öğretim elemanı, kredisi ve içeriği bu sayfada yazar" in chunks[0].text
    assert "Ada ÖRNEK" not in chunks[0].text
    now[0] += 1
    search(query)
    assert len([path for path in seen if path.startswith("ebs.")]) == 2


def test_a_course_page_read_before_is_not_asked_again() -> None:
    search, seen = wide_site()
    query = ask([], "student_affairs", "Bilgisayar Mühendisliği", "BM303")
    assert search(query) == search(query)
    assert len([path for path in seen if path.startswith("ebs.")]) == 1


def test_a_page_keeps_the_addresses_of_its_files() -> None:
    # The academic calendar and the timetables are files: the page's own text says only "tıklayınız".
    html = """<div class="icerik-govde"><p>Takvim için
    <a href="https://www.bilecik.edu.tr/dosya/1_BM 2026.pdf">tıklayınız</a>, <a href="/main">ana sayfa</a>,
    <a href="https://evil.example.com/dosya/x.pdf">dosya</a></p></div>"""
    text = page_text(html)
    assert "tıklayınız (https://bilecik.edu.tr/dosya/1_BM%202026.pdf)" in text  # without "www."
    assert "evil.example.com" not in text and "(https://bilecik.edu.tr/main)" not in text


def test_a_long_title_that_is_the_question_keeps_the_sites_place() -> None:
    # Web set, 2026-12-31: the fewest extra words put "Diploma Eki" before the page that answers.
    found = [
        ("lost", "Diplomamı kaybettim/diplomam çalındı ne yapmam gerekir?"),
        ("x", "Diploma Eki"),
    ]
    assert best_first(found, "diploma", date(2026, 12, 31)) == found


def test_the_exact_title_comes_first_and_past_years_last() -> None:
    # 2026-12-30, the real site: a 2024-2025 calendar and holiday hours came before the valid ones.
    found = [
        ("a", "Kurban Bayramı Çalışma Saatleri"),
        ("b", "2024-2025 Çalışma Saatleri"),
        ("c", "Çalışma Saatleri"),
        ("d", "2025-2026 Çalışma Saatleri"),
        ("e", "2026-2027 Çalışma Saatleri"),
        ("f", "2025 Çalışma Saatleri"),
    ]
    ranked = best_first(found, "çalışma saatleri", date(2026, 12, 30))
    assert [url for url, _ in ranked] == ["c", "e", "a", "b", "d", "f"]


@pytest.mark.parametrize(
    ("title", "today", "past"),
    [
        ("2025-2026 Akademik Takvim", date(2026, 12, 30), True),
        ("2025-2026 Akademik Takvim", date(2026, 6, 1), False),  # that year is still running
        ("2026 - 2027 Güz", date(2026, 12, 30), False),
        ("2026 Yaz Okulu", date(2027, 3, 1), False),
        ("Madde 1923 hakkında", date(2026, 12, 30), False),  # not a school year
        ("Akademik Takvim", date(2026, 12, 30), False),
    ],
)
def test_a_title_of_a_past_academic_year(title: str, today: date, past: bool) -> None:
    assert is_past(title, today) is past


def test_a_current_page_of_another_site_beats_an_old_one_of_the_closest() -> None:
    today = date(2026, 12, 30)
    old = [("o1", "2024-2025 Akademik Takvim"), ("o2", "2023-2024 Akademik Takvim")]
    new = [("n1", "Akademik Takvim"), ("n2", "Akademik Takvim Duyurusu")]
    chosen = top_pages(["ogrenciisleri", "main"], [old, new], today)
    assert [url for _, url, _ in chosen] == ["n1", "n2", "o1"]


@pytest.mark.parametrize(
    "href",
    [
        "/bilgisayar/Icerik/../../admin",
        "/bilgisayar/Icerik/%2e%2e/%2E%2E/admin",
        "/bilgisayar/Icerik/..%2f..%2fadmin",
        "/bilgisayar/Icerik/..%5c..%5cadmin",
        "/bilgisayar/Icerik/%252e%252e/admin",
    ],
)
def test_a_result_link_cannot_climb_out_of_the_units_pages(href: str) -> None:
    good = '<a href="/bilgisayar/Icerik/Ders_Programı_7dbd1">Ders Programı</a>'
    found = result_links(f'<a href="{href}">Ders Programı</a>{good}', "bilgisayar")
    assert found == [
        ("https://bilecik.edu.tr/bilgisayar/Icerik/Ders_Programı_7dbd1", "Ders Programı")
    ]


def test_a_page_in_an_impossible_character_set_never_fails_the_ticket() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        html = RESULTS if "icerikara" in request.url.path else PAGE
        headers = {"Content-Type": "text/html; charset=hex"}  # known to Python, but not for text
        return httpx.Response(200, content=html.encode(), headers=headers)

    chunks = fake_site(httpx.MockTransport(handle))(ask(["yatay"], "student_affairs"))
    assert "Kayıt silme işlemleriniz başlatılacaktır." in chunks[0].text


def test_the_whole_site_step_has_a_worst_case() -> None:
    # One slow search, one more started just before the limit, then the pages: the student waits.
    slowest = site.SECOND_TERM_BEFORE + 2 * site.BODY_SECONDS
    assert slowest <= 10


def test_a_course_without_a_lecturer_yet_says_so_and_names_the_coordinator() -> None:
    # The real page of a spring course in December: the lecturer's field is empty.
    html = """<tr><td>EBS Koordinatörü</td><td><span>Ada ÖRNEK (Yıl: 2025 - 2026) </span></td></tr>
    <tr><td class="">Ders Veren</td><td> </td></tr>"""
    assert catalogue_text(html).splitlines() == [
        "Bu dersin EBS koordinatörü: Ada ÖRNEK (Yıl: 2025 - 2026).",
        "Bu dersi veren öğretim elemanı: bu sayfada henüz yazmıyor.",
    ]


def test_the_weekly_hours_and_credits_of_a_course_are_read() -> None:
    html = """<table><thead><tr><td>Ders Adı</td><td>Kodu</td><td>Yarıyıl</td><td>T+U Saat</td>
    <td>AKTS</td></tr></thead><tr><td class="c">Bilgisayar Mimarisi</td><td>BM303</td><td>5</td>
    <td class="c">3 + 1</td>

    <td class="c">4,0</td></tr></table>"""
    assert catalogue_text(html).splitlines() == [
        "Bu dersin haftalık saati (teori + uygulama): 3 + 1.",
        "Bu dersin AKTS kredisi: 4,0.",
    ]


def test_a_course_page_quoted_without_its_line_breaks_is_still_a_quote() -> None:
    # Web set, 2026-12-31: the right lecturer was withheld, because the model left out a line and
    # joined the others with spaces. As sentences, every line is checked on its own.
    text = catalogue_text(
        "<td>Dersin Verilişi</td><td>Yüz yüze</td><td>EBS Koordinatörü</td><td>Prof. Dr. Can UZ</td>"
        "<td>Ders Veren</td><td>Prof. Dr. Ada ÖRNEK</td>"
    )
    first, _, last = text.splitlines()
    assert is_grounded(f"{first} {last}", [text])
    assert is_grounded(last, [text])  # two-word names alone are too short to prove anything
    assert not is_grounded("Bu dersi veren öğretim elemanı: Dr. Öğr. Üyesi Başka Bir KİŞİ.", [text])
