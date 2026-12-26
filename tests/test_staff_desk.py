"""Tests for the staff console's access rule when two staff members act at the same moment."""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import pytest
from fakes import fake_result as result

from helpdesk.domain.staff import Staff
from helpdesk.services import staff_desk
from helpdesk.services.errors import NotFound
from helpdesk.storage import db as store
from helpdesk.storage.db import Connection
from helpdesk.storage.staff import insert_staff
from helpdesk.storage.tickets import get_ticket, list_events, reassign, save_ticket


def wait_until_blocked(db: Connection, pid: int) -> None:
    """Until the other connection waits for a row lock (at most 5 seconds)."""
    for _ in range(500):
        row = db.execute("SELECT cardinality(pg_blocking_pids(%s)) AS n", (pid,)).fetchone()
        if row and row["n"]:
            return
        time.sleep(0.01)
    raise AssertionError("the second staff member never had to wait")


@pytest.mark.parametrize(
    "act",
    [
        lambda c, staff, number: staff_desk.reassign(c, staff, number, "sks"),
        lambda c, staff, number: staff_desk.reply(c, staff, number, "too late"),
    ],
    ids=["reassign", "reply"],
)
def test_staff_cannot_change_a_ticket_that_just_left_their_office(
    db: Connection, schema: str, act: Callable[[Connection, Staff, int], object]
) -> None:
    clerk = insert_staff(db, "ayse@bilecik.edu.tr", "Ayşe", "staff", "fees", "hash")
    number = save_ticket(db, "q", "tr", result(False))  # in the fees office
    other = store.connect(None, schema)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with db.transaction():  # a colleague's move, not finished yet
                reassign(db, number, "it", clerk.id)
                late = pool.submit(act, other, clerk, number)
                wait_until_blocked(db, other.info.backend_pid)
            with pytest.raises(NotFound):
                late.result(timeout=10)
    finally:
        other.close()
    ticket = get_ticket(db, number)
    assert ticket is not None and ticket.office == "it" and ticket.status == "open"
    assert [e.kind for e in list_events(db, number)] == ["created", "reassigned"]
