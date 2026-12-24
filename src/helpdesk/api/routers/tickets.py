"""The student's endpoints: HTTP only. Input checks and rate limits here; the rules are in
services/student_tickets.py."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from helpdesk.api.deps import Services, ServicesDep
from helpdesk.api.security import CleanText, client_ip
from helpdesk.core.logs import get_logger
from helpdesk.services import student_tickets
from helpdesk.services.errors import Conflict, NotFound
from helpdesk.services.student_tickets import TicketOut, TicketStatusOut

logger = get_logger(__name__)


class TicketIn(BaseModel):
    """What the page sends: the student's message and the page language."""

    text: CleanText = Field(min_length=1, max_length=2000)
    language: Literal["tr", "en"]


class LookupIn(BaseModel):
    """A student checks one of their tickets (sent in the body, so the code is never logged)."""

    ticket_id: int
    code: str = Field(min_length=1, max_length=100)


class CodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=100)


class DetailsIn(BaseModel):
    """The student's one answer to the follow-up question (with the code, so only they can)."""

    code: str = Field(min_length=1, max_length=100)
    text: CleanText = Field(min_length=1, max_length=1000)


class FeedbackIn(BaseModel):
    code: str = Field(min_length=1, max_length=100)
    helpful: bool


@contextmanager
def limited_run(request: Request, services: Services, key: str | None = None) -> Iterator[None]:
    """Around every model run. The limits are checked before it, so a refused request never costs a
    Gemini call. `key` names the details of one ticket: the same ones never run twice at once."""
    visitor = client_ip(request, services.settings.client_ip_header)
    # Take the place first, then check. The lock is held only for a moment, never while waiting for
    # the database; of two requests for the last place, at least one sees the other.
    with services.running_lock:
        if key is not None and key in services.running:
            raise HTTPException(status_code=409, detail="These details are already being answered.")
        others = services.running.count(None)
        services.running.append(key)
    try:
        counted_at = check_ticket_limits(services, visitor, others)
        try:
            yield
        except (NotFound, Conflict):
            raise  # refused, not failed: guessing a ticket's code uses the allowance
        except Exception:
            if services.refund_limiter.allow(visitor):
                services.ticket_limiter.give_back(visitor, counted_at)
            raise
    finally:
        with services.running_lock:
            services.running.remove(key)


def check_ticket_limits(services: Services, visitor: str, others: int) -> float:
    """Refuses the request, or returns when it was counted. `others`: the new tickets in progress."""
    cap = services.settings.daily_ticket_cap
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    with services.pool.connection() as db:
        if student_tickets.daily_cap_reached(db, cap, midnight, others):
            raise HTTPException(
                status_code=429, detail="The assistant is busy today. Try tomorrow."
            )
    counted_at = services.ticket_limiter.admit(visitor)
    if counted_at is None:
        logger.info("visitor_rate_limited")  # never the address itself
        raise HTTPException(status_code=429, detail="Too many questions. Please wait a minute.")
    return counted_at


def check_lookup_limits(request: Request, services: ServicesDep) -> None:
    if not services.lookup_limiter.allow(client_ip(request, services.settings.client_ip_header)):
        logger.info("lookup_rate_limited")
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a minute.")


router = APIRouter(prefix="/api/tickets")


@router.post("")
def create_ticket(ticket: TicketIn, request: Request, services: ServicesDep) -> TicketOut:
    """Run the whole pipeline for one student message."""
    with limited_run(request, services):
        return student_tickets.submit_ticket(
            ticket.text, ticket.language, services.pipeline, services.database()
        )


@router.post("/lookup", dependencies=[Depends(check_lookup_limits)])
def lookup_ticket(body: LookupIn, services: ServicesDep) -> TicketStatusOut:
    """The student's own view of a ticket: status and the answer they received."""
    with services.pool.connection() as db:
        return student_tickets.lookup(db, body.ticket_id, body.code)


@router.post(
    "/{ticket_id}/human",
    dependencies=[Depends(check_lookup_limits)],
    responses={409: {"description": "Staff already answered this ticket."}},
)
def ask_for_a_person(ticket_id: int, body: CodeIn, services: ServicesDep) -> TicketStatusOut:
    """The student's "Still need help?" button: the automatic answer did not solve it, so a person
    in the ticket's office takes over (docs/decisions/0016). Asking twice, or on a forwarded ticket,
    changes nothing."""
    with services.pool.connection() as db:
        return student_tickets.ask_for_a_person(db, ticket_id, body.code)


@router.post(
    "/{ticket_id}/details",
    responses={
        404: {"description": "Unknown ticket or wrong code."},
        409: {"description": "The ticket takes no (more) details."},
    },
)
def add_details(
    ticket_id: int, body: DetailsIn, request: Request, services: ServicesDep
) -> TicketOut:
    """The student answers the assistant's question on a vague ticket, once (docs/decisions/0023).
    A model run, so it has the same limits as a new ticket."""
    # The code is in the key, so a stranger with a wrong code cannot block the student.
    with limited_run(request, services, key=f"{ticket_id}:{body.code}"):
        return student_tickets.add_details(
            ticket_id, body.code, body.text, services.pipeline, services.database()
        )


@router.post("/{ticket_id}/feedback", status_code=204, dependencies=[Depends(check_lookup_limits)])
def give_feedback(ticket_id: int, body: FeedbackIn, services: ServicesDep) -> None:
    """Thumbs up / down on an answer; the last choice counts."""
    with services.pool.connection() as db:
        student_tickets.give_feedback(db, ticket_id, body.code, body.helpful)
