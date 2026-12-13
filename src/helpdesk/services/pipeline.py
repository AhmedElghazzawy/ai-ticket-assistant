"""The whole assistant for one ticket: classify | search -> grounded answer, then decide."""

import contextvars
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from helpdesk.ai.answer import draft_answer
from helpdesk.ai.classifier import classify
from helpdesk.ai.provider import LLMProvider
from helpdesk.domain.decision import decide
from helpdesk.domain.knowledge import Chunk
from helpdesk.domain.offices import OFFICE_OF, OfficeId
from helpdesk.domain.outputs import Classification
from helpdesk.domain.records import TicketResult, top_score
from helpdesk.retrieval.search import search
from helpdesk.storage.db import Database

# One ticket through the whole assistant: (text, language, database) -> result. The app binds the
# model (process_ticket with Gemini); tests pass a fake.
Pipeline = Callable[[str, str, Database], TicketResult]
# (search words, office) -> pages of the university site (retrieval/site.py; a fake in tests).
SiteLookup = Callable[[list[str], OfficeId], list[Chunk]]

Hits = list[tuple[float, Chunk]]


def process_ticket(
    ticket: str,
    language: str,
    database: Database,
    llm: LLMProvider,
    site: SiteLookup | None = None,
) -> TicketResult:
    """Run every step. The draft is always made: if a human takes over, they get it as a starting point.
    The answer does not need the labels, so the classifier runs at the same time as search + answer:
    the student waits for the slower of the two model calls, not for both. Only when the answer says
    the documents do not cover the question is the office's site searched and the answer written
    again with its pages (docs/decisions/0024): one more model call, for those tickets only."""
    with ThreadPoolExecutor(max_workers=1) as worker:
        # A copy of this request's context, so the classifier's logs keep the request_id.
        labels = worker.submit(contextvars.copy_context().run, classify, ticket, llm)
        hits = search(ticket, database, language=language)
        answer = draft_answer(ticket, [chunk for _, chunk in hits], language, llm)
        classification = labels.result()  # re-raises the classifier's error, if it failed
    if site is not None and not answer.covered and (pages := site_pages(classification, site)):
        hits = hits + pages
        answer = draft_answer(ticket, [chunk for _, chunk in hits], language, llm)
    decision = decide(
        classification, top_score(hits), answer, {chunk.id: chunk.text for _, chunk in hits}
    )
    return TicketResult(classification=classification, hits=hits, answer=answer, decision=decision)


def site_pages(classification: Classification, site: SiteLookup) -> Hits:
    """Pages from the office's site, scored 0: the documents' best score still decides "weak match".
    Never for an escalated and urgent ticket: only a person answers those (docs/decisions/0020)."""
    if classification.escalate and classification.priority == "urgent":
        return []
    if not classification.search_terms:
        return []
    pages = site(classification.search_terms, OFFICE_OF[classification.category])
    return [(0.0, page) for page in pages]
