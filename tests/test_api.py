"""Tests for the web API. The real pipeline is replaced by a fake one, so no Gemini calls are made."""

import hashlib
import json
import threading
import tomllib
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, NoReturn

import httpx2
import pytest
from fakes import CHUNK, fake_result
from fastapi.testclient import TestClient
from harness import PASSWORD, Api

from helpdesk.api.security import RateLimiter
from helpdesk.core import tracing
from helpdesk.core.paths import ROOT
from helpdesk.domain.decision import MIN_SCORE, SimpleReason, WeakMatch
from helpdesk.domain.records import TicketResult
from helpdesk.services import student_tickets
from helpdesk.services.errors import AssistantUnavailable


@pytest.fixture
def built_app(tmp_path: Path, api: Api) -> Api:
    """A tiny fake frontend build, so these tests do not need npm."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>APP</html>")
    (dist / "assets" / "app.js").write_text("console.log('js')")
    (tmp_path / ".env").write_text("GEMINI_API_KEY=secret")  # next to dist, like the real one
    api.services.dist_dir = dist
    return api


def test_app_files_are_served(built_app: Api) -> None:
    assert built_app.client.get("/").text == "<html>APP</html>"
    assert built_app.client.get("/assets/app.js").text == "console.log('js')"


def test_app_addresses_get_the_app_so_its_router_can_pick_the_page(built_app: Api) -> None:
    assert built_app.client.get("/staff/tickets/2").text == "<html>APP</html>"


def test_unknown_api_address_is_a_404_not_the_app(built_app: Api) -> None:
    response = built_app.client.get("/api/nope")
    assert response.status_code == 404 and "APP" not in response.text


def test_path_traversal_cannot_read_files_outside_the_app(built_app: Api) -> None:
    for path in ("/../.env", "/%2e%2e/.env", "/assets/../../.env"):
        assert "secret" not in built_app.client.get(path).text


@pytest.mark.parametrize("path", ["/%00", "/" + "a" * 5000])
def test_an_address_no_file_can_have_gets_the_app(built_app: Api, path: str) -> None:
    # The file system refuses a NUL character and a very long name: an unknown page, not a crash.
    assert built_app.client.get(path).text == "<html>APP</html>"


def test_empty_text_is_rejected(api: Api) -> None:
    assert api.ask(text="").status_code == 422


def test_unknown_language_is_rejected(api: Api) -> None:
    assert api.ask(language="de").status_code == 422


# Stress tests: bad input is refused BEFORE any Gemini call is paid for.
def count_pipeline_calls(api: Api) -> list[str]:
    calls: list[str] = []

    def fake(text: str, *args: object) -> TicketResult:
        calls.append(text)
        return fake_result(auto_send=False)

    api.use_pipeline(fake)
    return calls


@pytest.mark.parametrize("text", ["   ", "\n\t \n", "\u3000"])  # spaces, newlines, wide space
def test_blank_text_is_rejected_without_calling_the_model(api: Api, text: str) -> None:
    calls = count_pipeline_calls(api)
    assert api.ask(text=text).status_code == 422
    assert calls == []


def test_text_length_limit_is_exact(api: Api) -> None:
    calls = count_pipeline_calls(api)
    assert api.ask(text="a" * 2000).status_code == 200
    assert api.ask(text="a" * 2001).status_code == 422
    assert len(calls) == 1


def test_nul_character_is_rejected_without_calling_the_model(
    api: Api,
) -> None:
    # Postgres cannot store NUL in text: without this check, the model would run, then saving fails.
    calls = count_pipeline_calls(api)
    assert api.ask(text="Harç\x00 iade").status_code == 422
    assert calls == []


def test_text_is_trimmed_before_the_model_sees_it(api: Api) -> None:
    calls = count_pipeline_calls(api)
    api.ask(text="  Harç iade edilir mi?\n")
    assert calls == ["Harç iade edilir mi?"]


def test_html_in_a_ticket_stays_plain_text_for_staff(api: Api) -> None:
    attack = "<script>alert('x')</script><img src=x onerror=alert(1)> Harç?"
    api.use_pipeline(lambda *args: fake_result(auto_send=False))
    api.ask(text=attack)
    queue = api.staff().get("/api/staff/tickets").json()
    assert queue[0]["text"] == attack  # exact text as data; the page shows it as text, never HTML


def test_forwarded_ticket_never_shows_the_draft(api: Api) -> None:
    api.use_pipeline(lambda *args: fake_result(auto_send=False))
    response = api.ask()
    assert response.status_code == 200
    assert response.json()["reply"] is None
    assert response.json()["sources"] == []
    assert "SECRET DRAFT" not in response.text  # not even hidden somewhere in the response
    assert response.json()["general_help"] is None  # urgent escalation: no AI text at all
    assert "SECRET GENERAL HELP" not in response.text


def test_auto_sent_answer_has_reply_and_source(api: Api) -> None:
    api.use_pipeline(lambda *args: fake_result(auto_send=True))
    body = api.ask().json()
    assert body["reply"] == "SECRET DRAFT"
    assert body["sources"] == [
        {
            "id": CHUNK.id,
            "title": "Katkı Payı ve İadeler",
            "section": "Kayıt sildirince iade",
            "source": "Öğrenci İşleri SSS",  # shown on the card (e.g. "Resmî olmayan kaynak: ...")
            "url": CHUNK.url,
            "web": False,  # a checked document, not a university web page (ADR 0024)
        }
    ]
    assert body["office"] == "fees"  # an ID: the page shows the name in the student's language


def test_partly_answered_ticket_shows_first_help(api: Api) -> None:
    # Forwarded because the documents answer only part: the cited part helps the student now.
    partly = fake_result(False, forward_reason=SimpleReason(code="not_covered"))
    api.use_pipeline(lambda *args: partly)
    body = api.ask().json()
    assert body["auto_send"] is False
    assert body["first_help"] is True
    assert body["reply"] == "SECRET DRAFT"
    assert [source["id"] for source in body["sources"]] == [CHUNK.id]


def test_uncovered_ticket_shows_general_help(api: Api) -> None:
    # The documents miss it: the student gets labeled general advice now, and the office answers.
    partly = fake_result(False, forward_reason=SimpleReason(code="not_covered"))
    api.use_pipeline(lambda *args: partly)
    assert api.ask().json()["general_help"] == "SECRET GENERAL HELP"


def test_weak_match_shows_general_help_but_not_the_draft(api: Api) -> None:
    weak = fake_result(False, forward_reason=WeakMatch(score=0.5, min=MIN_SCORE))
    api.use_pipeline(lambda *args: weak)
    body = api.ask().json()
    assert body["reply"] is None and body["sources"] == []  # the cited part was not checked
    assert body["general_help"] == "SECRET GENERAL HELP"


def test_answer_explains_how_it_was_decided(api: Api) -> None:
    # "Nasıl karar verildi?": reason codes and the match score, never the draft or model text.
    partly = fake_result(False, forward_reason=SimpleReason(code="not_covered"))
    api.use_pipeline(lambda *args: partly)
    body = api.ask().json()
    assert body["reasons"] == [{"code": "not_covered"}]
    assert body["top_score"] == 0.8 and body["min_score"] == MIN_SCORE
    assert "ai_reason" not in body  # the model's own explanation stays with staff


def test_urgent_escalated_ticket_shows_no_first_help(api: Api) -> None:
    api.use_pipeline(lambda *args: fake_result(False, escalate=True, priority="urgent"))
    body = api.ask().json()
    assert body["first_help"] is False
    assert body["reply"] is None


def test_escalated_ticket_that_is_not_urgent_shows_the_checked_help(api: Api) -> None:
    # A refund: staff decide, but the student sees the checked steps now (docs/decisions/0020).
    escalated = fake_result(False, escalate=True, forward_reason=SimpleReason(code="escalation"))
    api.use_pipeline(lambda *args: escalated)
    body = api.ask().json()
    assert body["first_help"] is True and body["reply"] == "SECRET DRAFT"
    assert body["general_help"] == "SECRET GENERAL HELP"


def test_urgent_escalation_shows_emergency(api: Api) -> None:
    api.use_pipeline(lambda *args: fake_result(False, escalate=True, priority="urgent"))
    assert api.ask().json()["emergency"] is True


def test_when_no_model_answers_the_message_still_reaches_a_person(api: Api) -> None:
    # Live, 2026-12-26: a question ended in an error twice, and nobody at the university saw it.
    def broken(*args: object) -> NoReturn:
        raise RuntimeError("internal secret details")

    api.use_pipeline(broken)
    response = api.ask("Kampüste şarj istasyonu var mı?")
    assert response.status_code == 200
    assert "internal secret details" not in response.text
    body = response.json()
    assert body["reasons"] == [{"code": "assistant_down"}]
    assert not body["auto_send"] and not body["first_help"] and not body["emergency"]
    assert body["reply"] is None and body["general_help"] is None and body["follow_up"] is None
    [waiting] = api.staff().get("/api/staff/tickets").json()
    assert waiting["id"] == body["ticket_id"] and waiting["office"] == "duty"
    assert waiting["text"] == "Kampüste şarj istasyonu var mı?"
    assert (
        waiting["priority"] == "high"
    )  # nobody knows how urgent it is: not at the end of the queue


def test_every_ticket_gets_a_number(api: Api) -> None:
    api.use_pipeline(lambda *args: fake_result(auto_send=False))
    first, second = api.ask().json()["ticket_id"], api.ask().json()["ticket_id"]
    assert second == first + 1


# ---------------------------------------------------------------- staff console


def forwarded_ticket(api: Api) -> int:
    """A student sends a ticket that is forwarded (a billing ticket: office "fees")."""
    api.use_pipeline(lambda *args: fake_result(auto_send=False))
    return int(api.ask().json()["ticket_id"])


def test_staff_pages_need_a_login(api: Api) -> None:
    number = forwarded_ticket(api)
    for response in (
        api.client.get("/api/staff/tickets"),
        api.client.get(f"/api/staff/tickets/{number}"),
        api.client.post(f"/api/staff/tickets/{number}/reply", json={"reply": "x"}),
        api.client.get("/api/auth/me"),
    ):
        assert response.status_code == 401
        assert "Harç" not in response.text  # no student data without a login


def test_login_sets_a_safe_cookie_and_me_returns_the_staff_member(api: Api) -> None:
    browser = api.staff("staff", "fees")
    response = browser.post(
        "/api/auth/login", json={"email": "staff-fees@bilecik.edu.tr", "password": PASSWORD}
    )
    cookie = response.headers["set-cookie"]  # exactly what the browser receives
    for flag in ("HttpOnly", "Secure", "SameSite=lax", "Path=/api"):
        assert flag in cookie
    assert browser.get("/api/auth/me").json()["office"] == "fees"


def test_wrong_password_and_unknown_email_get_the_same_answer(api: Api) -> None:
    api.staff("staff", "fees")
    wrong = api.client.post(
        "/api/auth/login", json={"email": "staff-fees@bilecik.edu.tr", "password": "nope"}
    )
    unknown = api.client.post(
        "/api/auth/login", json={"email": "no@bilecik.edu.tr", "password": "nope"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()  # nobody learns which emails exist


def test_too_many_wrong_passwords_are_slowed_down(api: Api) -> None:
    api.staff("staff", "fees")
    body = {"email": "staff-fees@bilecik.edu.tr", "password": "wrong guess"}
    codes = [api.client.post("/api/auth/login", json=body).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_logout_ends_the_session(api: Api) -> None:
    browser = api.staff()
    assert browser.post("/api/auth/logout").is_success
    assert browser.get("/api/auth/me").status_code == 401


def test_staff_see_only_their_office_and_admins_see_all(api: Api) -> None:
    number = forwarded_ticket(api)  # office "fees"
    fees, it, admin = api.staff("staff", "fees"), api.staff("staff", "it"), api.staff()
    assert [t["id"] for t in fees.get("/api/staff/tickets").json()] == [number]
    assert it.get("/api/staff/tickets").json() == []
    assert it.get(f"/api/staff/tickets/{number}").status_code == 404  # hidden, not "forbidden"
    assert it.post(f"/api/staff/tickets/{number}/reply", json={"reply": "x"}).status_code == 404
    assert [t["id"] for t in admin.get("/api/staff/tickets").json()] == [number]


def test_changes_from_another_website_are_refused(api: Api) -> None:
    number = forwarded_ticket(api)
    browser = api.staff()
    evil = browser.post(
        f"/api/staff/tickets/{number}/reply",
        json={"reply": "x"},
        headers={"Origin": "https://evil.example"},
    )
    assert evil.status_code == 403  # CSRF: the staff member's cookie must not work for them
    same = browser.post(
        f"/api/staff/tickets/{number}/reply",
        json={"reply": "ok"},
        headers={"Origin": "https://testserver"},
    )
    assert same.is_success


def test_staff_queue_lists_open_tickets_with_the_draft(api: Api) -> None:
    number = forwarded_ticket(api)
    [ticket] = api.staff().get("/api/staff/tickets").json()
    assert ticket["id"] == number and ticket["status"] == "open"
    assert ticket["draft"] == "SECRET DRAFT"  # staff DO see the draft (students never do)
    assert ticket["reasons"] == [{"code": "escalation"}, {"code": "urgent"}]


def test_unknown_ticket_numbers_give_404(api: Api) -> None:
    assert api.staff().get("/api/staff/tickets/999").status_code == 404


def test_reply_closes_the_ticket_and_a_second_reply_is_refused(
    api: Api,
) -> None:
    number = forwarded_ticket(api)
    browser = api.staff()
    sent = browser.post(f"/api/staff/tickets/{number}/reply", json={"reply": "  Merhaba.  "})
    assert sent.json()["status"] == "handled" and sent.json()["final_reply"] == "Merhaba."
    assert browser.get("/api/staff/tickets").json() == []  # out of the queue
    again = browser.post(f"/api/staff/tickets/{number}/reply", json={"reply": "Again"})
    assert again.status_code == 409  # two staff members cannot both answer one ticket


def test_staff_see_who_did_what_on_a_ticket(api: Api) -> None:
    number = forwarded_ticket(api)
    fees = api.staff(role="staff", office="fees")
    fees.post(f"/api/staff/tickets/{number}/reply", json={"reply": "Dilekçe verin."})
    events = fees.get(f"/api/staff/tickets/{number}/history").json()
    assert [(e["kind"], e["staff_name"]) for e in events] == [
        ("created", None),
        ("replied", "Test"),
    ]
    assert events[0]["to_office"] == "fees"


def test_ticket_history_follows_the_office_rule(api: Api) -> None:
    number = forwarded_ticket(api)  # office "fees"
    assert api.client.get(f"/api/staff/tickets/{number}/history").status_code == 401
    it_staff = api.staff(role="staff", office="it")
    assert it_staff.get(f"/api/staff/tickets/{number}/history").status_code == 404


@pytest.mark.parametrize("reply", ["", "  \n ", "Merhaba\x00"])
def test_a_reply_without_usable_text_is_rejected(api: Api, reply: str) -> None:
    # Only spaces closed the ticket with an empty answer; NUL cannot be stored (2026-12-24).
    number = forwarded_ticket(api)
    browser = api.staff()
    response = browser.post(f"/api/staff/tickets/{number}/reply", json={"reply": reply})
    assert response.status_code == 422
    assert browser.get(f"/api/staff/tickets/{number}").json()["status"] == "open"


def test_a_login_email_that_cannot_be_stored_is_rejected(api: Api) -> None:
    body = {"email": "ayse\x00@bilecik.edu.tr", "password": "x"}
    assert api.client.post("/api/auth/login", json=body).status_code == 422


def test_reassign_accepts_only_real_offices(api: Api) -> None:
    number = forwarded_ticket(api)
    browser = api.staff()
    moved = browser.patch(f"/api/staff/tickets/{number}", json={"office": "student_affairs"})
    assert moved.json()["office"] == "student_affairs"
    wrong = browser.patch(f"/api/staff/tickets/{number}", json={"office": "rectorate"})
    assert wrong.status_code == 422


def test_health_check_answers_ok(api: Api) -> None:
    response = api.client.get("/api/health")
    assert response.status_code == 200 and response.json() == {"status": "ok"}


def test_the_database_pool_is_closed_when_the_app_stops(api: Api) -> None:
    with TestClient(api.app) as running:  # `with` runs the app's startup and shutdown
        assert running.get("/api/health").is_success
        with api.database():  # the pool opens on first use
            pass
    assert api.services.pool.pool is not None and api.services.pool.pool.closed


# ---------------------------------------------------------------- abuse protection


def cheap(api: Api) -> Api:
    """A fake, cheap pipeline (every test app starts with empty counters)."""
    api.use_pipeline(lambda *args: fake_result(auto_send=False))
    return api


def test_one_visitor_gets_at_most_5_tickets_a_minute(api: Api) -> None:
    cheap(api)
    codes = [api.ask().status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


def test_the_limit_is_per_visitor(api: Api) -> None:
    cheap(api)
    for _ in range(5):
        api.ask()
    other = api.visitor("203.0.113.9")
    assert api.ask("Merhaba", client=other).is_success


def test_the_whole_system_has_a_daily_cap(make_api: Callable[..., Api]) -> None:
    api = cheap(make_api(daily_ticket_cap=2))
    visitors = [api.visitor(f"203.0.113.{n}") for n in range(3)]
    codes = [api.ask("Merhaba", client=v).status_code for v in visitors]
    assert codes == [200, 200, 429]  # different visitors, same daily ceiling


class SlowPipeline:
    """A fake pipeline that waits in the middle of its first run, so a second request can arrive."""

    def __init__(self, result: TicketResult) -> None:
        self.result = result
        self.calls = 0
        self.started, self.go_on = threading.Event(), threading.Event()

    def __call__(self, *args: object) -> TicketResult:
        self.calls += 1
        if self.calls == 1:
            self.started.set()
            assert self.go_on.wait(10)
        return self.result


def test_requests_at_the_same_moment_cannot_pass_the_daily_cap(
    make_api: Callable[..., Api],
) -> None:
    # Only saved tickets counted, so every request that arrived during a run passed (2026-12-24).
    api = make_api(daily_ticket_cap=1)
    slow = SlowPipeline(fake_result(auto_send=False))
    api.use_pipeline(slow)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(api.ask, client=api.visitor("203.0.113.1"))
        assert slow.started.wait(10)
        second = api.ask(client=api.visitor("203.0.113.2"))
        slow.go_on.set()
        assert first.result().status_code == 200
    assert second.status_code == 429 and slow.calls == 1


def test_a_slow_database_does_not_hold_up_every_other_request(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The lock was held while a request waited for a connection, so all others queued behind it.
    held: list[bool] = []

    def spy(*args: object) -> bool:
        held.append(api.services.running_lock.locked())
        return False

    monkeypatch.setattr(student_tickets, "daily_cap_reached", spy)
    api.use_pipeline(lambda *args: fake_result(auto_send=False))
    assert api.ask().status_code == 200
    assert held == [False]


def test_a_failed_run_gives_back_its_own_count(monkeypatch: pytest.MonkeyPatch) -> None:
    # It took back the newest one: the count of another question, asked while this one was running.
    clock = iter([0.0, 50.0, 70.0])
    monkeypatch.setattr("helpdesk.api.security.time.monotonic", lambda: next(clock))
    limiter = RateLimiter(((1, 30.0), (9, 1000.0)))
    failed = limiter.admit("visitor")
    assert failed is not None and limiter.allow("visitor")  # at 0 s and at 50 s
    limiter.give_back("visitor", failed)
    assert not limiter.allow("visitor")  # at 70 s the question of 50 s still counts


@pytest.fixture
def broken_save(monkeypatch: pytest.MonkeyPatch) -> None:
    """The database refuses every new ticket: the one failure that still loses a message."""

    def refuse(*args: object, **kwargs: object) -> NoReturn:
        raise AssistantUnavailable("The assistant is not available right now.")

    monkeypatch.setattr(student_tickets, "submit_ticket", refuse)


@pytest.mark.usefixtures("broken_save")
def test_a_message_that_was_not_saved_does_not_use_up_any_allowance(api: Api) -> None:
    # During an outage, five tries locked a student out for a minute, thirty for a day (2026-12-24).
    assert [api.ask().status_code for _ in range(7)] == [503] * 7


@pytest.mark.usefixtures("broken_save")
def test_a_message_that_always_fails_is_not_a_free_way_to_use_the_model(api: Api) -> None:
    api.services.refund_limiter = RateLimiter(((2, 86_400.0),))
    codes = [api.ask().status_code for _ in range(8)]
    assert codes == [503] * 7 + [429]  # two given back, then the normal five a minute


def test_a_blocked_request_costs_nothing(api: Api) -> None:
    calls: list[int] = []

    def counting_pipeline(*args: object) -> TicketResult:
        calls.append(1)
        return fake_result(auto_send=False)

    api.use_pipeline(counting_pipeline)
    for _ in range(7):
        api.ask()
    assert len(calls) == 5  # the pipeline (Gemini) never ran for the refused requests


@pytest.mark.parametrize(
    ("first", "second", "same"),
    [
        ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", True),  # one home: it owns the whole /64
        ("2001:db8:1:2::1", "2001:db8:1:3::1", False),
        ("::ffff:203.0.113.1", "203.0.113.1", True),  # the same IPv4 address, written as IPv6
        ("::ffff:203.0.113.1", "::ffff:203.0.113.2", False),
        ("203.0.113.1", "203.0.113.2", False),
    ],
)
def test_an_ipv6_visitor_is_limited_as_one_network(
    make_api: Callable[..., Api], first: str, second: str, same: bool
) -> None:
    api = cheap(make_api(client_ip_header="cf-connecting-ip"))
    api.services.ticket_limiter = RateLimiter(((1, 60.0),))
    assert api.ask(headers={"CF-Connecting-IP": first}).status_code == 200
    again = api.ask(headers={"CF-Connecting-IP": second}).status_code
    assert again == (429 if same else 200)


def test_a_huge_request_body_is_refused_before_it_is_read(api: Api) -> None:
    # A 50 MB message was read into memory and only then refused as too long.
    calls = count_pipeline_calls(api)
    assert api.ask("a" * 200_000).status_code == 413

    def pieces() -> Iterator[bytes]:  # no Content-Length header: counted while it arrives
        for _ in range(20):
            yield b"a" * 10_000

    refused = api.client.post("/api/tickets", content=pieces())
    assert refused.status_code == 413 and calls == []
    assert refused.headers["x-request-id"]  # refused requests are logged like all others


def test_the_longest_staff_reply_fits_in_the_body_limit(api: Api) -> None:
    number = forwarded_ticket(api)
    longest = json.dumps({"reply": "😀" * 5000})  # 12 bytes each once escaped: the worst case
    sent = api.staff().post(
        f"/api/staff/tickets/{number}/reply",
        content=longest,
        headers={"Content-Type": "application/json"},
    )
    assert sent.status_code == 200


@pytest.mark.parametrize("path", ["/", "/api/auth/options", "/api/staff/tickets"])
def test_every_answer_forbids_framing_and_guessing_the_file_type(api: Api, path: str) -> None:
    headers = api.client.get(path).headers  # also on refused requests (the staff queue: 401)
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["content-security-policy"] == "frame-ancestors 'none'"
    assert headers["strict-transport-security"] == "max-age=31536000"  # after one visit: HTTPS only


def test_an_uptime_monitor_may_ask_with_head(api: Api) -> None:
    # Many free monitors send HEAD; a 405 would be reported as "the site is down".
    assert api.client.head("/api/health").status_code == 200


def test_the_api_says_the_released_version(api: Api) -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert api.client.get("/openapi.json").json()["info"]["version"] == project["version"]


def test_a_faked_ip_header_is_ignored_unless_a_proxy_is_configured(api: Api) -> None:
    # Without CLIENT_IP_HEADER, a bot sending a new fake address each time must still be limited.
    cheap(api)
    codes = [
        api.ask("Merhaba", headers={"CF-Connecting-IP": f"198.51.100.{n}"}).status_code
        for n in range(6)
    ]
    assert codes == [200] * 5 + [429]


def test_behind_a_trusted_proxy_each_real_visitor_has_its_own_limit(
    make_api: Callable[..., Api],
) -> None:
    # On Render every request comes through Cloudflare; the real visitor is in CF-Connecting-IP.
    api = cheap(make_api(client_ip_header="cf-connecting-ip"))
    for _ in range(5):
        api.ask("Merhaba", headers={"CF-Connecting-IP": "198.51.100.1"})
    other = api.ask("Merhaba", headers={"CF-Connecting-IP": "198.51.100.2"})
    assert other.is_success  # same proxy address, different real visitor
    same = api.ask("Merhaba", headers={"CF-Connecting-IP": "198.51.100.1"})
    assert same.status_code == 429


# ---------------------------------------------------------------- student: status and feedback


def lookup(api: Api, ticket_id: int, code: str) -> httpx2.Response:
    # POST, not a URL: the secret code never appears in server logs
    return api.client.post("/api/tickets/lookup", json={"ticket_id": ticket_id, "code": code})


def test_new_ticket_gets_a_secret_code_and_only_its_hash_is_stored(
    api: Api,
) -> None:
    api.use_pipeline(lambda *args: fake_result(auto_send=False))
    body = api.ask().json()
    code = body["access_code"]
    assert len(code) >= 20  # 128+ random bits: impossible to guess
    with api.database() as db:
        row = db.execute(
            "SELECT access_hash FROM tickets WHERE id = %s", (body["ticket_id"],)
        ).fetchone()
    assert row is not None
    assert row["access_hash"] == hashlib.sha256(code.encode()).hexdigest()  # never the code itself


def test_the_sources_and_the_contact_stay_with_an_automatic_answer(api: Api) -> None:
    # The chat is gone after a reload; "Taleplerim" is the only place left to check the answer.
    api.use_pipeline(lambda *args: fake_result(auto_send=True))
    body = api.ask().json()
    found = lookup(api, body["ticket_id"], body["access_code"]).json()
    for shown in ("reply", "sources", "general_help", "office_contact", "first_help"):
        assert found[shown] == body[shown]
    assert found["sources"][0]["url"].startswith("https://")


def test_first_help_can_be_read_again_until_a_person_replies(api: Api) -> None:
    # A non-urgent escalation: the student already saw this checked help in the chat.
    api.use_pipeline(
        lambda *args: fake_result(False, forward_reason=SimpleReason(code="escalation"))
    )
    body = api.ask().json()
    number, code = body["ticket_id"], body["access_code"]
    found = lookup(api, number, code).json()
    assert found["status"] == "open" and found["first_help"] is True
    assert found["reply"] == "SECRET DRAFT" and found["sources"] == body["sources"]
    api.staff().post(f"/api/staff/tickets/{number}/reply", json={"reply": "Dilekçe verin."})
    answered = lookup(api, number, code).json()
    assert answered["reply"] == "Dilekçe verin." and answered["first_help"] is False
    assert answered["sources"] == [] and answered["general_help"] is None  # not the staff's words


def test_student_sees_the_status_and_then_the_staff_reply(api: Api) -> None:
    api.use_pipeline(lambda *args: fake_result(auto_send=False))
    body = api.ask().json()
    number, code = body["ticket_id"], body["access_code"]
    first = lookup(api, number, code).json()
    assert first["status"] == "open" and first["reply"] is None
    assert "SECRET DRAFT" not in lookup(api, number, code).text  # the unchecked draft stays private
    api.staff().post(f"/api/staff/tickets/{number}/reply", json={"reply": "Dilekçe verin."})
    later = lookup(api, number, code).json()
    assert later["status"] == "handled" and later["reply"] == "Dilekçe verin."


def test_auto_sent_ticket_shows_its_answer(api: Api) -> None:
    api.use_pipeline(lambda *args: fake_result(auto_send=True))
    body = api.ask().json()
    found = lookup(api, body["ticket_id"], body["access_code"]).json()
    assert found["status"] == "auto_sent" and found["reply"] == "SECRET DRAFT"


def test_a_general_answer_is_shown_and_never_called_official(api: Api) -> None:
    general = fake_result(False, forward_reason=SimpleReason(code="general_question"))
    api.use_pipeline(lambda *args: general)
    body = api.ask().json()
    assert body["general_help"] == "SECRET GENERAL HELP" and not body["auto_send"]
    found = lookup(api, body["ticket_id"], body["access_code"]).json()
    assert found["status"] == "auto_sent" and found["general_help"] == "SECRET GENERAL HELP"
    assert found["general_answer"]  # "My tickets" must not name an office that never saw it
    ask_for_a_person(api, body["ticket_id"], body["access_code"])
    assert not lookup(api, body["ticket_id"], body["access_code"]).json()["general_answer"]


def test_wrong_code_and_unknown_ticket_look_exactly_the_same(
    api: Api,
) -> None:
    api.use_pipeline(lambda *args: fake_result(auto_send=False))
    body = api.ask().json()
    wrong_code = lookup(api, body["ticket_id"], "x" * 22)
    unknown_ticket = lookup(api, body["ticket_id"] + 1000, body["access_code"])
    assert wrong_code.status_code == unknown_ticket.status_code == 404
    assert wrong_code.json() == unknown_ticket.json()  # nobody can probe which numbers exist


def test_feedback_needs_the_code_and_the_last_choice_counts(
    api: Api,
) -> None:
    api.use_pipeline(lambda *args: fake_result(auto_send=True))
    body = api.ask().json()
    number, code = body["ticket_id"], body["access_code"]
    url = f"/api/tickets/{number}/feedback"
    assert api.client.post(url, json={"code": "x" * 22, "helpful": True}).status_code == 404
    assert api.client.post(url, json={"code": code, "helpful": True}).status_code == 204
    assert api.client.post(url, json={"code": code, "helpful": False}).status_code == 204
    with api.database() as db:
        row = db.execute("SELECT feedback FROM tickets WHERE id = %s", (number,)).fetchone()
    assert row is not None and row["feedback"] == "not_helpful"


def ask_for_a_person(api: Api, ticket_id: int, code: str) -> httpx2.Response:
    return api.client.post(f"/api/tickets/{ticket_id}/human", json={"code": code})


def test_student_can_send_an_auto_answered_ticket_to_a_specialist(api: Api) -> None:
    api.use_pipeline(lambda *args: fake_result(auto_send=True))
    body = api.ask().json()
    number, code = body["ticket_id"], body["access_code"]
    sent = ask_for_a_person(api, number, code)
    assert sent.status_code == 200 and sent.json()["status"] == "open"
    found = lookup(api, number, code).json()
    assert found["status"] == "open" and found["human_requested"]
    assert found["reply"] == "SECRET DRAFT"  # the AI answer they already got stays visible
    [queued] = api.staff().get("/api/staff/tickets").json()  # staff see it, marked
    assert queued["id"] == number and queued["human_requested_at"] is not None


def test_asking_for_a_specialist_needs_the_right_code(api: Api) -> None:
    api.use_pipeline(lambda *args: fake_result(auto_send=True))
    body = api.ask().json()
    wrong_code = ask_for_a_person(api, body["ticket_id"], "x" * 22)
    unknown_ticket = ask_for_a_person(api, body["ticket_id"] + 1000, body["access_code"])
    assert wrong_code.status_code == unknown_ticket.status_code == 404
    assert wrong_code.json() == unknown_ticket.json()


def test_a_ticket_staff_already_answered_cannot_be_reopened(api: Api) -> None:
    api.use_pipeline(lambda *args: fake_result(auto_send=False))
    body = api.ask().json()
    number = body["ticket_id"]
    api.staff().post(f"/api/staff/tickets/{number}/reply", json={"reply": "Dilekçe verin."})
    assert ask_for_a_person(api, number, body["access_code"]).status_code == 409


def test_asking_for_a_specialist_is_rate_limited(api: Api) -> None:
    api.services.lookup_limiter = RateLimiter(((3, 60.0),))
    answers = [ask_for_a_person(api, 1, "x" * 22).status_code for _ in range(4)]
    assert answers == [404, 404, 404, 429]


def test_lookups_are_rate_limited_per_visitor(api: Api) -> None:
    api.services.lookup_limiter = RateLimiter(((3, 60.0),))
    answers = [lookup(api, 1, "x" * 22).status_code for _ in range(4)]
    assert answers == [404, 404, 404, 429]  # free to answer, but not unlimited


def test_insights_need_a_login_and_follow_the_office(api: Api) -> None:
    forwarded_ticket(api)  # a billing ticket: office "fees"
    assert api.client.get("/api/staff/insights").status_code == 401
    admin = api.staff().get("/api/staff/insights").json()
    assert admin["total"] == 1 and admin["outcomes"]["waiting"] == 1
    assert admin["by_category"]["billing"] == 1
    it_staff = api.staff(role="staff", office="it").get("/api/staff/insights").json()
    assert it_staff["total"] == 0  # IT staff never count the fees office's tickets


def test_forwarded_ticket_shows_whom_to_contact_meanwhile(api: Api) -> None:
    # A billing ticket goes to the fees office, part of Student Affairs: its official phone and
    # e-mail come from code (domain/offices.py), never from the model.
    api.use_pipeline(lambda *args: fake_result(auto_send=False))
    body = api.ask().json()
    assert body["office_contact"]["phone"] == "0228 214 10 71"
    assert body["office_contact"]["email"] == "ogrenciisleri@bilecik.edu.tr"


# A vague ticket ("obs calismiyor"): forwarded for a reason that still allows help, with a question.
VAGUE = fake_result(
    False, forward_reason=SimpleReason(code="not_covered"), follow_up="Hangi sayfa?"
)


def details(api: Api, ticket: dict[str, Any], text: str = "Giriş sayfası hata veriyor") -> Any:
    return api.client.post(
        f"/api/tickets/{ticket['ticket_id']}/details",
        json={"code": ticket["access_code"], "text": text},
    )


def test_a_vague_ticket_asks_back_and_the_answer_runs_in_the_same_ticket(api: Api) -> None:
    calls: list[str] = []

    def pipeline(text: str, *args: object) -> TicketResult:
        calls.append(text)
        return VAGUE if len(calls) == 1 else fake_result(auto_send=True)

    api.use_pipeline(pipeline)
    first = api.ask(text="obs calismiyor").json()
    assert first["follow_up"] == "Hangi sayfa?"
    second = details(api, first)
    assert second.status_code == 200
    body = second.json()
    assert body["ticket_id"] == first["ticket_id"] and body["auto_send"] is True
    assert body["follow_up"] is None  # one round only
    # The model sees the original message and the student's answer together.
    assert calls == ["obs calismiyor", "obs calismiyor\n\nGiriş sayfası hata veriyor"]
    assert details(api, first).status_code == 409  # a second answer is refused


def test_the_same_details_sent_twice_at_once_run_the_model_once(api: Api) -> None:
    # Only one could be saved, but every copy paid for a model run (2026-12-24).
    api.use_pipeline(lambda *args: VAGUE)
    first = api.ask().json()
    slow = SlowPipeline(fake_result(auto_send=True))
    api.use_pipeline(slow)
    with ThreadPoolExecutor(max_workers=1) as pool:
        winner = pool.submit(details, api, first)
        assert slow.started.wait(10)
        copy = details(api, first)
        slow.go_on.set()
        assert winner.result().status_code == 200
    assert copy.status_code == 409 and slow.calls == 1


def test_details_need_the_code(api: Api) -> None:
    api.use_pipeline(lambda *args: VAGUE)
    first = api.ask().json()
    wrong = {**first, "access_code": "wrong-code"}
    codes = [details(api, wrong).status_code for _ in range(5)]
    assert codes == [404] * 4 + [429]  # a wrong code uses the allowance: guessing stays limited


def test_blank_details_are_refused_before_any_model_call(api: Api) -> None:
    api.use_pipeline(lambda *args: VAGUE)
    first = api.ask().json()
    calls = count_pipeline_calls(api)
    assert details(api, first, text="   ").status_code == 422
    assert calls == []


def test_details_never_take_an_escalated_ticket_away_from_a_person(api: Api) -> None:
    # A late refund (escalated, not urgent) asks back; the second run no longer saw the escalation
    # and sent an automatic answer, so the ticket left the queue (2026-12-24).
    first_run = fake_result(
        False,
        escalate=True,
        forward_reason=SimpleReason(code="escalation"),
        follow_up="Hangi dönem?",
    )
    second_run = fake_result(auto_send=True)
    second_run.answer.evidence = CHUNK.text  # a quote the real check accepts
    runs = iter([first_run, second_run])
    api.use_pipeline(lambda *args: next(runs))
    first = api.ask().json()
    body = details(api, first, text="Güz dönemi").json()
    assert body["auto_send"] is False
    assert [reason["code"] for reason in body["reasons"]] == ["escalation"]
    # The checked answer still helps meanwhile, as on every escalated ticket that is not urgent.
    assert body["first_help"] is True and body["emergency"] is False
    [ticket] = api.staff().get("/api/staff/tickets?status=open").json()
    assert ticket["escalate"] is True and ticket["details"] == "Güz dönemi"


def test_an_escalated_ticket_that_becomes_urgent_shows_no_ai_text(api: Api) -> None:
    first_run = fake_result(
        False, escalate=True, forward_reason=SimpleReason(code="escalation"), follow_up="Ne oldu?"
    )
    urgent = fake_result(False, priority="urgent", forward_reason=SimpleReason(code="urgent"))
    runs = iter([first_run, urgent])
    api.use_pipeline(lambda *args: next(runs))
    body = details(api, api.ask().json()).json()
    assert body["emergency"] is True
    assert body["reply"] is None and body["general_help"] is None


def test_an_urgent_escalation_never_asks_back(api: Api) -> None:
    # Crisis, harassment, a hijacked account: only a person talks to the student (ADR 0020).
    urgent = fake_result(False, escalate=True, priority="urgent", follow_up="Ne oldu?")
    api.use_pipeline(lambda *args: urgent)
    first = api.ask().json()
    assert first["follow_up"] is None
    calls = count_pipeline_calls(api)
    assert details(api, first).status_code == 409
    assert calls == []  # refused before the model is asked


def test_the_app_turns_tracing_on_only_with_an_endpoint(
    make_api: Callable[..., Api], monkeypatch: pytest.MonkeyPatch
) -> None:
    # ADR 0026: the app sends spans only where OTEL_ENDPOINT points (e.g. a local Jaeger).
    seen: list[str] = []
    monkeypatch.setattr(tracing, "configure", seen.append)
    make_api(otel_endpoint="http://127.0.0.1:4318")
    assert seen == ["http://127.0.0.1:4318"]
