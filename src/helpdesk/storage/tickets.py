"""The ticket table: save a processed ticket, the staff queue, the student's own view, the demo queue."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from psycopg.types.json import Jsonb

from helpdesk.core.paths import DATA_DIR
from helpdesk.domain.decision import answered_in_general
from helpdesk.domain.knowledge import is_web
from helpdesk.domain.offices import OFFICE_OF, OfficeId
from helpdesk.domain.records import (
    Feedback,
    Status,
    StoredSource,
    StoredTicket,
    TicketEvent,
    TicketResult,
)
from helpdesk.domain.tickets import Language
from helpdesk.storage.db import Connection, token_hash

# The demo queue (tools/make_demo_tickets.py builds it from the dataset and its real results).
DEMO_PATH = DATA_DIR / "demo_tickets.json"


def _result_columns(result: TicketResult) -> dict[str, Any]:
    """The columns a pipeline run fills, for a new ticket and for a ticket the student detailed."""
    c, decision, answer = result.classification, result.decision, result.answer
    cited = {chunk.id: chunk for _, chunk in result.hits}
    sources = [
        StoredSource(
            id=i,
            title=cited[i].title,
            section=cited[i].section,
            source=cited[i].source,
            url=cited[i].url,
            web=is_web(i),
        )
        for i in answer.sources
        if i in cited  # a cited id that was never retrieved is not shown (the decision flags it)
    ]
    return {
        "category": c.category,
        "priority": c.priority,
        "escalate": c.escalate,
        "ai_reason": c.reason,
        "office": OFFICE_OF[c.category],
        "auto_send": decision.auto_send,
        "reasons": Jsonb([reason.model_dump() for reason in decision.reasons]),
        "top_score": result.top_score,
        "draft": answer.reply,
        "covered": answer.covered,
        "sources": Jsonb([source.model_dump() for source in sources]),
        "general_help": answer.general_help,
        "follow_up": answer.follow_up,
        "status": "auto_sent" if decision.auto_send or answered_in_general(decision) else "open",
    }


def save_ticket(
    connection: Connection,
    text: str,
    language: Language,
    result: TicketResult,
    access_hash: str | None = None,
) -> int:
    """Store one processed ticket and return its number. Auto-sent tickets are stored too (for statistics)."""
    values = {"language": language, "text": text, **_result_columns(result)}
    values["access_hash"] = access_hash
    names = ", ".join(values)
    placeholders = ", ".join(f"%({name})s" for name in values)
    row = connection.execute(
        f"WITH ticket AS (INSERT INTO tickets ({names}) VALUES ({placeholders})"  # noqa: S608 - fixed names
        " RETURNING id, created_at, office)"
        # The first history event, in the same statement: a ticket never exists without it.
        " INSERT INTO ticket_events (ticket_id, at, kind, detail)"
        " SELECT id, created_at, 'created', jsonb_build_object('to', office) FROM ticket"
        " RETURNING ticket_id AS id",
        values,
    ).fetchone()
    if row is None:  # RETURNING always gives the new row; checked so the type is a plain int
        raise RuntimeError("Postgres did not return the new ticket number.")
    return int(row["id"])


def add_details(
    connection: Connection, ticket_id: int, code: str, details: str, result: TicketResult
) -> bool:
    """The student answered the follow-up question: the new run replaces the answer in the same
    ticket, the original text is kept. Only once, only with the code, only while no person has
    replied. The update checks this itself, so two answers at the same moment cannot both win
    (ADR 0023). An office chosen by staff stays: a person knew better than the labels."""
    # The question stays the one the student answered: staff read it next to the answer.
    values = {k: v for k, v in _result_columns(result).items() if k != "follow_up"}
    assignments = ", ".join(f"{name} = %({name})s" for name in values if name != "office")
    with connection.transaction():
        # Wait for a move by staff that is happening right now, so the statement below sees it.
        connection.execute("SELECT id FROM tickets WHERE id = %s FOR UPDATE", (ticket_id,))
        row = connection.execute(
            f"WITH old AS (SELECT id, office FROM tickets WHERE id = %(id)s),"  # noqa: S608 - fixed names
            f" detailed AS (UPDATE tickets SET {assignments}, details = %(details)s,"
            " office = CASE WHEN EXISTS (SELECT FROM ticket_events"
            " WHERE ticket_id = %(id)s AND kind = 'reassigned') THEN office ELSE %(office)s END"
            " WHERE id = %(id)s AND access_hash = %(hash)s AND NOT demo AND status = 'open'"
            " AND details IS NULL AND follow_up <> '' RETURNING id, office)"
            " INSERT INTO ticket_events (ticket_id, kind, detail)"
            " SELECT id, 'details_added',"
            " jsonb_build_object('from', old.office, 'to', detailed.office)"
            " FROM detailed JOIN old USING (id) RETURNING ticket_id",
            {**values, "details": details, "id": ticket_id, "hash": token_hash(code)},
        ).fetchone()
    return row is not None


PRIORITY_ORDER = (
    "CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END"
)


def count_tickets_since(connection: Connection, since: datetime) -> int:
    """How many real (not demo) tickets arrived since this time (for the daily cap)."""
    row = connection.execute(
        "SELECT count(*) AS n FROM tickets WHERE NOT demo AND created_at >= %s", (since,)
    ).fetchone()
    return int(row["n"]) if row else 0


def list_tickets(
    connection: Connection, status: Status, office: OfficeId | None = None, demo: bool = False
) -> list[StoredTicket]:
    """Tickets with this status (only this office's, if given; real or demo, never both),
    most urgent first, then the longest wait first."""
    rows = connection.execute(
        "SELECT * FROM tickets"
        " WHERE status = %s AND (%s::text IS NULL OR office = %s) AND demo = %s"
        f" ORDER BY {PRIORITY_ORDER}, created_at, id",  # our own constant, not user input
        (status, office, office, demo),
    ).fetchall()
    return [StoredTicket.model_validate(row) for row in rows]


def get_ticket(connection: Connection, ticket_id: int) -> StoredTicket | None:
    """One ticket, or None if the number does not exist."""
    row = connection.execute("SELECT * FROM tickets WHERE id = %s", (ticket_id,)).fetchone()
    return StoredTicket.model_validate(row) if row else None


def lock_ticket(connection: Connection, ticket_id: int) -> None:
    """Nobody else can change this ticket until the caller's transaction ends."""
    connection.execute("SELECT FROM tickets WHERE id = %s FOR UPDATE", (ticket_id,))


def find_for_student(connection: Connection, ticket_id: int, code: str) -> StoredTicket | None:
    """The ticket, only with its secret code. A wrong code and an unknown number both give None."""
    row = connection.execute(
        "SELECT * FROM tickets WHERE id = %s AND access_hash = %s AND NOT demo",
        (ticket_id, token_hash(code)),
    ).fetchone()
    return StoredTicket.model_validate(row) if row else None


def save_feedback(connection: Connection, ticket_id: int, code: str, feedback: Feedback) -> bool:
    """The student's thumbs up / down (the last choice counts). False if number or code is wrong."""
    row = connection.execute(
        "UPDATE tickets SET feedback = %s, feedback_at = now()"
        " WHERE id = %s AND access_hash = %s AND NOT demo RETURNING id",
        (feedback, ticket_id, token_hash(code)),
    ).fetchone()
    return row is not None


def request_human(connection: Connection, ticket_id: int, code: str) -> Status | None:
    """The student is not helped by the automatic answer: put the ticket in its office's queue.
    Only an auto-sent ticket moves; an open one is already with a person and a handled one already
    has the staff reply, so those stay as they are. Returns the status afterwards, or None if the
    number or code is wrong."""
    moved = connection.execute(
        "WITH moved AS (UPDATE tickets SET status = 'open', human_requested_at = now()"
        " WHERE id = %s AND access_hash = %s AND NOT demo AND status = 'auto_sent'"
        " RETURNING id, human_requested_at)"
        " INSERT INTO ticket_events (ticket_id, at, kind)"
        " SELECT id, human_requested_at, 'human_requested' FROM moved RETURNING ticket_id",
        (ticket_id, token_hash(code)),
    ).fetchone()
    if moved is not None:
        return "open"
    found = find_for_student(connection, ticket_id, code)
    return found.status if found else None


def mark_handled(connection: Connection, ticket_id: int, final_reply: str, staff_id: int) -> bool:
    """Staff finished this ticket. Returns False if it was not open any more. One atomic statement:
    if two staff members send at the same moment, exactly one of them wins, and only the winner's
    reply is in the history."""
    row = connection.execute(
        "WITH handled AS (UPDATE tickets SET status = 'handled', final_reply = %s, handled_at = now()"
        " WHERE id = %s AND status = 'open' RETURNING id, handled_at)"
        " INSERT INTO ticket_events (ticket_id, at, kind, staff_id)"
        " SELECT id, handled_at, 'replied', %s FROM handled RETURNING ticket_id",
        (final_reply, ticket_id, staff_id),
    ).fetchone()
    return row is not None


def reassign(connection: Connection, ticket_id: int, office: OfficeId, staff_id: int) -> None:
    """Staff moved the ticket to another office (moving it to the office it is in records nothing).
    Every part of one statement sees the same snapshot, so `old` is the office before the move."""
    connection.execute(
        "WITH old AS (SELECT id, office FROM tickets WHERE id = %(id)s),"
        " moved AS (UPDATE tickets SET office = %(office)s"
        " WHERE id = %(id)s AND office <> %(office)s RETURNING id)"
        " INSERT INTO ticket_events (ticket_id, kind, staff_id, detail)"
        " SELECT id, 'reassigned', %(staff_id)s,"
        " jsonb_build_object('from', old.office, 'to', %(office)s::text)"
        " FROM moved JOIN old USING (id)",
        {"id": ticket_id, "office": office, "staff_id": staff_id},
    )


def list_events(connection: Connection, ticket_id: int) -> list[TicketEvent]:
    """The ticket's history, oldest first, with the staff member's name where staff acted."""
    rows = connection.execute(
        "SELECT e.at, e.kind, s.name AS staff_name,"
        " e.detail ->> 'from' AS from_office, e.detail ->> 'to' AS to_office"
        " FROM ticket_events e LEFT JOIN staff s ON s.id = e.staff_id"
        " WHERE e.ticket_id = %s ORDER BY e.at, e.id",
        (ticket_id,),
    ).fetchall()
    return [TicketEvent.model_validate(row) for row in rows]


def reset_demo_tickets(connection: Connection) -> int:
    """Put the demo queue back to its starting state (every demo login gets a fresh queue).
    Only demo rows are touched: real tickets are never changed."""
    samples: list[dict[str, Any]] = json.loads(DEMO_PATH.read_text(encoding="utf-8"))
    now = datetime.now(UTC)
    with connection.transaction():  # one transaction: the demo queue is never half-reset
        connection.execute("DELETE FROM tickets WHERE demo")
        with connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO tickets (created_at, language, text, category, priority, escalate,"
                " ai_reason, office, auto_send, reasons, top_score, draft, covered, sources,"
                " status, demo)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, false, %s, %s, %s, %s, %s, 'open', true)",
                [
                    (
                        now - timedelta(minutes=t["age_minutes"]),
                        t["language"],
                        t["text"],
                        t["category"],
                        t["priority"],
                        t["escalate"],
                        t["ai_reason"],
                        t["office"],
                        Jsonb(t["reasons"]),
                        t["top_score"],
                        t["draft"],
                        t["covered"],
                        Jsonb(t["sources"]),
                    )
                    for t in samples
                ],
            )
        connection.execute(  # each sample starts its history, like a real ticket
            "INSERT INTO ticket_events (ticket_id, at, kind, detail)"
            " SELECT id, created_at, 'created', jsonb_build_object('to', office)"
            " FROM tickets WHERE demo"
        )
    return len(samples)
