"""Tests for the ticket store, on a real Postgres (each test gets a fresh schema: conftest.py)."""

import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import psycopg
import pytest
from fakes import fake_result

from helpdesk.domain.decision import Decision, SimpleReason, WeakMatch
from helpdesk.domain.knowledge import Chunk
from helpdesk.domain.outputs import Answer, Classification
from helpdesk.domain.records import StoredSource, TicketResult
from helpdesk.domain.tickets import Category, Priority
from helpdesk.storage import db as store
from helpdesk.storage.db import Connection, token_hash
from helpdesk.storage.staff import insert_staff
from helpdesk.storage.tickets import (
    add_details,
    get_ticket,
    list_events,
    list_tickets,
    mark_handled,
    reassign,
    request_human,
    reset_demo_tickets,
    save_ticket,
)

CHUNK = Chunk(
    id="harc_ucretler.tr#5",
    doc="harc_ucretler",
    language="tr",
    title="Katkı Payı ve İadeler",
    source="Öğrenci İşleri SSS",
    url="https://bilecik.edu.tr/ogrenciisleri/Icerik/HARc_isLEMLERi",
    text="Kayıt sildirince iade\nGeri ödenmez.",
)


def result(auto_send: bool, priority: Priority = "low", follow_up: str = "") -> TicketResult:
    """A hand-made pipeline result: a billing ticket that cites one retrieved rule."""
    return TicketResult(
        classification=Classification(
            reason="the model's explanation", category="billing", priority=priority, escalate=False
        ),
        hits=[(0.6497, CHUNK)],
        answer=Answer(
            evidence="",
            covered=True,
            reply="a draft",
            sources=[CHUNK.id],
            general_help="general advice",
            follow_up=follow_up,
        ),
        decision=Decision(
            auto_send=auto_send,
            reasons=[]
            if auto_send
            else [SimpleReason(code="escalation"), WeakMatch(score=0.6497, min=0.65)],
        ),
    )


@pytest.fixture
def clerk(db: Connection) -> int:
    """A staff member's id: every reply and move is recorded with who made it."""
    return insert_staff(db, "ayse@bilecik.edu.tr", "Ayşe", "staff", "fees", "hash").id


def test_save_returns_increasing_ticket_numbers(db: Connection) -> None:
    first = save_ticket(db, "q1", "tr", result(False))
    second = save_ticket(db, "q2", "tr", result(False))
    assert second == first + 1


def test_everything_staff_need_is_saved_and_read_back(db: Connection) -> None:
    ticket = get_ticket(db, save_ticket(db, "Harç iade edilir mi?", "tr", result(False)))
    assert ticket is not None
    assert ticket.office == "fees"  # an office ID, not a name
    assert ticket.ai_reason == "the model's explanation"
    assert ticket.reasons == [SimpleReason(code="escalation"), WeakMatch(score=0.6497, min=0.65)]
    assert ticket.top_score == 0.6497 and ticket.covered and not ticket.demo
    assert ticket.created_at.utcoffset() == timedelta(0)  # UTC: every browser shows its local time
    [source] = ticket.sources
    assert (source.section, source.url) == ("Kayıt sildirince iade", CHUNK.url)


def test_general_help_is_saved_with_the_ticket(db: Connection) -> None:
    ticket = get_ticket(db, save_ticket(db, "Kartım çalışmıyor", "tr", result(False)))
    assert ticket is not None and ticket.general_help == "general advice"


def test_tickets_saved_before_general_help_still_load(
    schema: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Live rows from before migration 4 have no general help: they must load with an empty one.
    monkeypatch.setattr(store, "MIGRATIONS", {n: s for n, s in store.MIGRATIONS.items() if n <= 3})
    old = store.connect(None, schema)
    row = old.execute(
        "INSERT INTO tickets (language, text, category, priority, escalate, ai_reason, office,"
        " auto_send, reasons, top_score, draft, covered, sources, status)"
        " VALUES ('tr', 'q', 'billing', 'low', false, 'r', 'fees', false, '[]', 0.7, 'd', false,"
        " '[]', 'open') RETURNING id"
    ).fetchone()
    assert row is not None
    monkeypatch.undo()
    store.migrate(old)
    ticket = get_ticket(old, int(row["id"]))
    old.close()
    assert ticket is not None and ticket.general_help == ""


def test_unknown_ticket_number_gives_none(db: Connection) -> None:
    assert get_ticket(db, 999) is None


def test_forwarded_tickets_are_open_and_auto_sent_are_not(db: Connection) -> None:
    save_ticket(db, "forwarded", "tr", result(False))
    save_ticket(db, "answered", "tr", result(True))
    assert [t.text for t in list_tickets(db, "open")] == ["forwarded"]
    assert [t.text for t in list_tickets(db, "auto_sent")] == ["answered"]


def test_a_general_answer_is_closed_until_the_student_asks_for_a_person(db: Connection) -> None:
    # docs/decisions/0033: "what is recursion?" is no work for the staff queue.
    general = fake_result(False, forward_reason=SimpleReason(code="general_question"))
    number = save_ticket(db, "general", "tr", general, access_hash=store.token_hash(CODE))
    assert list_tickets(db, "open") == []
    assert request_human(db, number, CODE) == "open"
    assert [t.id for t in list_tickets(db, "open")] == [number]


def test_queue_shows_urgent_first(db: Connection) -> None:
    save_ticket(db, "low one", "tr", result(False, "low"))
    save_ticket(db, "urgent one", "tr", result(False, "urgent"))
    assert list_tickets(db, "open")[0].text == "urgent one"


def test_mark_handled_moves_ticket_out_of_the_queue(db: Connection, clerk: int) -> None:
    number = save_ticket(db, "q", "tr", result(False))
    assert mark_handled(db, number, "final answer from staff", clerk)
    assert list_tickets(db, "open") == []
    handled = list_tickets(db, "handled")[0]
    assert handled.final_reply == "final answer from staff" and handled.handled_at


def test_only_one_reply_can_close_a_ticket(db: Connection, clerk: int) -> None:
    # One atomic UPDATE ... WHERE status = 'open': if two staff members send at the same
    # moment, exactly one wins and the other is told (no lost reply, no double answer).
    number = save_ticket(db, "q", "tr", result(False))
    assert mark_handled(db, number, "first", clerk) is True
    assert mark_handled(db, number, "second", clerk) is False
    ticket = get_ticket(db, number)
    assert ticket is not None and ticket.final_reply == "first"


CODE = "c" * 22  # a student's secret ticket code (only its hash is stored)


def test_student_can_send_an_auto_answered_ticket_to_a_person(db: Connection) -> None:
    number = save_ticket(db, "answered", "tr", result(True), access_hash=store.token_hash(CODE))
    assert request_human(db, number, CODE) == "open"
    [ticket] = list_tickets(db, "open")  # now in the office's queue
    assert ticket.id == number and ticket.human_requested_at is not None
    assert ticket.auto_send  # what the AI decided stays recorded: only the status moved


def test_asking_for_a_person_needs_the_code(db: Connection) -> None:
    number = save_ticket(db, "answered", "tr", result(True), access_hash=store.token_hash(CODE))
    assert request_human(db, number, "x" * 22) is None
    assert request_human(db, number + 1000, CODE) is None
    assert list_tickets(db, "open") == []


def test_asking_again_or_on_a_forwarded_ticket_changes_nothing(db: Connection, clerk: int) -> None:
    # A forwarded ticket is already with a person; a handled one already has the staff reply.
    forwarded = save_ticket(db, "f", "tr", result(False), access_hash=store.token_hash(CODE))
    assert request_human(db, forwarded, CODE) == "open"
    handled = save_ticket(db, "h", "tr", result(False), access_hash=store.token_hash(CODE))
    mark_handled(db, handled, "staff reply", clerk)
    assert request_human(db, handled, CODE) == "handled"
    for number in (forwarded, handled):
        ticket = get_ticket(db, number)
        assert ticket is not None and ticket.human_requested_at is None


def test_reassign_changes_the_office(db: Connection, clerk: int) -> None:
    number = save_ticket(db, "q", "tr", result(False))
    reassign(db, number, "student_affairs", clerk)
    ticket = get_ticket(db, number)
    assert ticket is not None and ticket.office == "student_affairs"


def test_sql_injection_text_is_stored_as_plain_text(db: Connection) -> None:
    attack = "'; DROP TABLE tickets; --"
    save_ticket(db, attack, "tr", result(False))
    assert list_tickets(db, "open")[0].text == attack  # the table still exists and holds the text


def test_migrations_are_recorded_and_running_them_again_changes_nothing(db: Connection) -> None:
    versions = [r["version"] for r in db.execute("SELECT version FROM schema_migrations")]
    assert versions == sorted(store.MIGRATIONS)
    save_ticket(db, "kept", "tr", result(False))
    store.migrate(db)  # e.g. a second app instance starting
    assert [r["version"] for r in db.execute("SELECT version FROM schema_migrations")] == versions
    assert [t.text for t in list_tickets(db, "open")] == ["kept"]


def test_database_address_comes_from_the_environment() -> None:
    # Production (Neon) sets DATABASE_URL as a secret; nothing is hard-coded.
    env = {**os.environ, "DATABASE_URL": "postgresql://u:p@neon.example/db", "PYTHONPATH": "src"}
    code = "from helpdesk.storage import db; print(db.database_url())"
    result_ = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert result_.stdout.strip() == "postgresql://u:p@neon.example/db"


def test_inside_a_priority_the_ticket_that_waited_longest_comes_first(db: Connection) -> None:
    reset_demo_tickets(db)  # demo tickets have back-dated arrival times
    queue = list_tickets(db, "open", demo=True)
    for priority in ("urgent", "high", "medium", "low"):
        times = [t.created_at for t in queue if t.priority == priority]
        assert times == sorted(times), priority  # oldest first, by real arrival time


def test_pool_replaces_connections_closed_by_the_server() -> None:
    # Neon's free database sleeps after ~5 idle minutes and closes every connection.
    # The next request must still work, not fail on a dead connection.
    pool = store.open_pool()
    try:
        held = [pool.getconn() for _ in range(pool.get_stats()["pool_available"])]
        pids = [c.execute("SELECT pg_backend_pid() AS pid").fetchone()["pid"] for c in held]  # type: ignore[index]
        for connection in held:
            pool.putconn(connection)
        with psycopg.connect(store.database_url(), autocommit=True) as admin:
            for pid in pids:  # what Neon does when it sleeps; wait until each one is really gone
                admin.execute("SELECT pg_terminate_backend(%s, 5000)", [pid])
        with pool.connection() as connection:
            assert connection.execute("SELECT 1 AS ok").fetchone() == {"ok": 1}
    finally:
        pool.close()


def test_sources_saved_before_the_source_field_still_load() -> None:
    # Live rows from before 2026-10-23 have no "source" key in their JSON.
    old = {"id": "harc_ucretler.tr#5", "title": "t", "section": "s", "url": "https://x"}
    assert StoredSource.model_validate(old).source == ""


def test_the_follow_up_question_is_saved_and_no_details_yet(db: Connection) -> None:
    number = save_ticket(db, "obs calismiyor", "tr", result(False, follow_up="Hangi sayfa?"))
    ticket = get_ticket(db, number)
    assert ticket is not None and ticket.follow_up == "Hangi sayfa?" and ticket.details is None


def test_details_update_the_same_ticket_once(db: Connection) -> None:
    # The student answers the question; the new run replaces the answer in the same ticket.
    number = save_ticket(
        db, "obs calismiyor", "tr", result(False, follow_up="Hangi sayfa?"), token_hash("c")
    )
    assert add_details(db, number, "c", "Giriş sayfası hata veriyor", result(True))
    ticket = get_ticket(db, number)
    assert ticket is not None and ticket.details == "Giriş sayfası hata veriyor"
    assert ticket.text == "obs calismiyor"  # the original message is kept as it was
    assert ticket.auto_send and ticket.status == "auto_sent"
    assert ticket.follow_up == "Hangi sayfa?"  # staff see the question the student answered
    assert [e.kind for e in list_events(db, number)] == ["created", "details_added"]
    # One round only: a second answer changes nothing.
    assert not add_details(db, number, "c", "again", result(False))


def test_adding_details_needs_the_code(db: Connection) -> None:
    number = save_ticket(db, "help", "tr", result(False, follow_up="?"), token_hash("c"))
    assert not add_details(db, number, "wrong", "details", result(True))
    ticket = get_ticket(db, number)
    assert ticket is not None and ticket.details is None


def test_no_details_after_staff_replied(db: Connection, clerk: int) -> None:
    number = save_ticket(db, "help", "tr", result(False, follow_up="?"), token_hash("c"))
    mark_handled(db, number, "staff answer", clerk)
    assert not add_details(db, number, "c", "details", result(True))


def vague_ticket(db: Connection) -> int:
    """A billing ticket (office "fees") with a question the student can answer (code "c")."""
    return save_ticket(db, "help", "tr", result(False, follow_up="?"), token_hash("c"))


def about(category: Category) -> TicketResult:
    """The second run's result, with another category than the first one."""
    again = result(False)
    labels = again.classification.model_copy(update={"category": category})
    return again.model_copy(update={"classification": labels})


def test_details_move_the_ticket_to_the_office_of_the_new_category(db: Connection) -> None:
    number = vague_ticket(db)
    assert add_details(db, number, "c", "OBS açılmıyor", about("account_access"))
    ticket = get_ticket(db, number)
    assert ticket is not None and ticket.office == "it"


def test_details_never_undo_a_move_by_staff(db: Connection, clerk: int) -> None:
    # The second run sent the ticket back out of the office a person had chosen (2026-12-24).
    number = vague_ticket(db)
    reassign(db, number, "sks", clerk)
    assert add_details(db, number, "c", "OBS açılmıyor", about("account_access"))
    ticket = get_ticket(db, number)
    assert ticket is not None and ticket.office == "sks"
    assert ticket.details == "OBS açılmıyor" and ticket.category == "account_access"
    last = list_events(db, number)[-1]
    assert (last.kind, last.from_office, last.to_office) == (
        "details_added",
        "sks",
        "sks",
    )


def test_a_move_at_the_same_moment_as_the_details_wins(
    db: Connection, schema: str, clerk: int
) -> None:
    number = vague_ticket(db)
    student = store.connect(None, schema)
    waiting = "SELECT wait_event_type = 'Lock' AS yes FROM pg_stat_activity WHERE pid = %s"
    with ThreadPoolExecutor(max_workers=1) as pool:
        with db.transaction():
            reassign(db, number, "sks", clerk)
            added = pool.submit(add_details, student, number, "c", "OBS", about("account_access"))
            with psycopg.connect(store.database_url(), autocommit=True) as watcher:
                for _ in range(200):  # until the student's update waits for the staff member's
                    row = watcher.execute(waiting, [student.info.backend_pid]).fetchone()
                    if row and row[0]:
                        break
                    time.sleep(0.02)
                else:
                    pytest.fail("the update never waited")
        assert added.result(timeout=5)
    student.close()
    ticket = get_ticket(db, number)
    assert ticket is not None and ticket.office == "sks"


def test_tickets_saved_before_follow_up_questions_still_load(
    schema: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(store, "MIGRATIONS", {n: s for n, s in store.MIGRATIONS.items() if n <= 6})
    old = store.connect(None, schema)
    number = save_ticket_v6(old)
    monkeypatch.undo()
    store.migrate(old)
    ticket = get_ticket(old, number)
    old.close()
    assert ticket is not None and ticket.follow_up == "" and ticket.details is None


def save_ticket_v6(connection: Connection) -> int:
    """A row as migration 6 stored it, without the follow-up columns."""
    row = connection.execute(
        "INSERT INTO tickets (language, text, category, priority, escalate, ai_reason, office,"
        " auto_send, reasons, top_score, draft, covered, sources, status)"
        " VALUES ('tr', 'q', 'billing', 'low', false, 'r', 'fees', false, '[]', 0.7, 'd', false,"
        " '[]', 'open') RETURNING id"
    ).fetchone()
    assert row is not None
    return int(row["id"])


def test_a_web_page_source_is_saved_as_one(db: Connection) -> None:
    # The page labels it "not checked by staff" (docs/decisions/0024); documents stay unmarked.
    page = CHUNK.model_copy(update={"id": "web#1", "doc": "web", "url": "https://bilecik.edu.tr/x"})
    base = result(False)
    with_page = base.model_copy(
        update={
            "hits": [*base.hits, (0.0, page)],
            "answer": base.answer.model_copy(update={"sources": [CHUNK.id, "web#1"]}),
        }
    )
    ticket = get_ticket(db, save_ticket(db, "Yatay geçiş?", "tr", with_page))
    assert ticket is not None
    assert [(s.id, s.web) for s in ticket.sources] == [(CHUNK.id, False), ("web#1", True)]
    old = {"id": "harc_ucretler.tr#5", "title": "t", "section": "s", "url": "https://x"}
    assert StoredSource.model_validate(old).web is False  # rows from before this change
