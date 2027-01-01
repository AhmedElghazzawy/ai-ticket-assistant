"""The whole assistant for one ticket: classify | search -> grounded answer, then decide."""

import contextvars
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from helpdesk.ai.answer import draft_answer
from helpdesk.ai.classifier import classify
from helpdesk.ai.provider import LLMProvider
from helpdesk.ai.resilience import NoModelAnswered
from helpdesk.core.logs import get_logger
from helpdesk.core.tracing import span
from helpdesk.domain.decision import MIN_SCORE, decide
from helpdesk.domain.knowledge import Chunk, SiteQuery, is_web
from helpdesk.domain.offices import OFFICE_OF
from helpdesk.domain.outputs import Answer, Classification
from helpdesk.domain.records import TicketResult, top_score
from helpdesk.retrieval.search import search
from helpdesk.storage.db import Database

logger = get_logger(__name__)

# One ticket through the whole assistant: (text, language, database) -> result. The app binds the
# model (process_ticket with Gemini); tests pass a fake.
Pipeline = Callable[[str, str, Database], TicketResult]
# What to look for -> pages of the university's sites (retrieval/site.py; a fake in tests).
SiteLookup = Callable[[SiteQuery], list[Chunk]]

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
    the student waits for the slower of the two model calls, not for both. Only when the documents
    do not cover the question, match it too weakly to show the answer, or only say where the asked
    fact is published, are the university's sites
    searched and the answer written again with their pages (docs/decisions/0024, 0034): one more
    model call, for those tickets only.
    One trace per ticket (docs/decisions/0026): labels, timings and counts, never the text."""
    with span(
        "ticket", {"helpdesk.language": language, "helpdesk.ticket_length": len(ticket)}
    ) as root:
        with ThreadPoolExecutor(max_workers=1) as worker:
            # A copy of this request's context, so the classifier's logs keep the request_id and
            # its span sits under this ticket's trace.
            labels = worker.submit(contextvars.copy_context().run, traced_classify, ticket, llm)
            with span("search"):
                hits = search(ticket, database, language=language)
            with span("answer"):
                answer = draft_answer(ticket, [chunk for _, chunk in hits], language, llm)
            classification = labels.result()  # re-raises the classifier's error, if it failed
        general = classification.category == "other" and answer.general_question  # no page can help
        answered = answer.covered and top_score(hits) >= MIN_SCORE
        missed = not answered or answer.look_up
        search_site = site is not None and missed and not general
        if site is not None and search_site and (pages := site_pages(classification, site)):
            answer, hits = answer_with_pages(ticket, language, llm, answer, hits, pages)
        decision = decide(
            classification,
            top_score(hits),
            answer,
            {chunk.id: chunk.checked_text for _, chunk in hits},
        )
        result = TicketResult(
            classification=classification, hits=hits, answer=answer, decision=decision
        )
        root.set_attributes(
            {
                "helpdesk.category": classification.category,
                "helpdesk.priority": classification.priority,
                "helpdesk.escalate": classification.escalate,
                "helpdesk.auto_send": decision.auto_send,
                "helpdesk.reasons": [reason.code for reason in decision.reasons],
                "helpdesk.top_score": round(result.top_score, 3),
                "helpdesk.web_pages": sum(is_web(chunk.id) for _, chunk in hits),
            }
        )
    return result


def answer_with_pages(
    ticket: str, language: str, llm: LLMProvider, first: Answer, hits: Hits, pages: Hits
) -> tuple[Answer, Hits]:
    """The answer written again with the site's pages, and every text it saw. The pages are an extra:
    if no live model answers in time, the first answer stands and goes on to a person. Evals never
    raise this error: there a failed call must stay visible, or it would change the score."""
    try:
        with span("answer_with_pages"):
            second = draft_answer(ticket, [chunk for _, chunk in hits + pages], language, llm)
    except NoModelAnswered:
        logger.warning("answer_with_pages_failed")
        return first, hits
    answer = without_unlabeled_page_text(first, second)
    if answer is first and first.covered:  # written before any page was read: it stays what it was
        return first, hits
    return answer, hits + pages


def without_unlabeled_page_text(first: Answer, second: Answer) -> Answer:
    """Nobody checked the pages, and the student sees that warning only on a reply that cites one. So
    the second answer counts only if it cites a page. The general advice and the question carry no such
    label: they stay those written before any page was read (docs/decisions/0024), or go if the page
    answers everything, because they were written for a question without an answer."""
    if not any(is_web(source) for source in second.sources):
        return first
    if second.covered:
        return second.model_copy(update={"general_help": "", "follow_up": ""})
    return second.model_copy(
        update={"general_help": first.general_help, "follow_up": first.follow_up}
    )


def traced_classify(ticket: str, llm: LLMProvider) -> Classification:
    with span("classify"):
        return classify(ticket, llm)


def site_pages(classification: Classification, site: SiteLookup) -> Hits:
    """Pages from the university's sites, scored 0: the documents' best score still decides "weak match".
    Never for an escalated and urgent ticket: only a person answers those (docs/decisions/0020)."""
    if classification.escalate and classification.priority == "urgent":
        return []
    query = SiteQuery(
        terms=classification.search_terms,
        office=OFFICE_OF[classification.category],
        unit=classification.unit,
        course=classification.course,
    )
    if not query.terms and not query.course:
        return []
    with span("site_search") as current:  # never the search words
        pages = site(query)
        current.set_attributes({"helpdesk.office": query.office, "helpdesk.pages": len(pages)})
    return [(0.0, page) for page in pages]
