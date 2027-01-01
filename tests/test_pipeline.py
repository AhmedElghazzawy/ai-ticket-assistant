"""Tests for the whole pipeline with every AI call faked (no Gemini calls, no database)."""

import threading
from contextlib import AbstractContextManager

import pytest
import structlog
from fakes import CHUNK, FakeLLM
from pydantic import BaseModel

from helpdesk.ai.provider import Output, Thinking
from helpdesk.ai.resilience import NoModelAnswered
from helpdesk.domain.knowledge import Chunk, SiteQuery
from helpdesk.domain.outputs import Answer, Classification
from helpdesk.services import pipeline
from helpdesk.storage.db import Connection


def no_database() -> AbstractContextManager[Connection]:
    raise AssertionError("search is faked: the pipeline itself never opens a connection")


LABELS = Classification(reason="fee question", category="billing", priority="low", escalate=False)
ANSWER = Answer(
    evidence="Geri ödenmez.", covered=True, reply="Ödenmez.", sources=[CHUNK.id], general_help=""
)


class MeetingLLM(FakeLLM):
    """Each call waits until the other call has started too: run one after the other, they never meet."""

    def __init__(self, *answers: BaseModel) -> None:
        super().__init__(*answers)
        self.meeting = threading.Barrier(2, timeout=2)

    def generate_json(
        self, stage: str, system: str, contents: str, schema: type[Output], thinking: Thinking
    ) -> Output:
        self.meeting.wait()  # BrokenBarrierError after 2 s if the other call never starts
        return super().generate_json(stage, system, contents, schema, thinking)


@pytest.fixture(autouse=True)
def fake_search(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pipeline, "search", lambda *_args, **_kwargs: [(0.8, CHUNK)])


def test_classifier_and_answer_run_at_the_same_time() -> None:
    # The answer does not need the labels, so the student waits for the slower call, not both.
    llm = MeetingLLM(LABELS, ANSWER)
    result = pipeline.process_ticket("Harç iade edilir mi?", "tr", no_database, llm)
    assert result.classification == LABELS
    assert result.answer == ANSWER


def test_a_failed_classifier_call_fails_the_ticket() -> None:
    class BrokenClassifier(FakeLLM):
        def generate_json(
            self, stage: str, system: str, contents: str, schema: type[Output], thinking: Thinking
        ) -> Output:
            if schema is Classification:
                raise TimeoutError("Gemini is busy")
            return super().generate_json(stage, system, contents, schema, thinking)

    with pytest.raises(TimeoutError):  # the API sends such a ticket to a person
        pipeline.process_ticket("Harç?", "tr", no_database, BrokenClassifier(LABELS, ANSWER))


def test_the_classifier_logs_keep_the_request_id() -> None:
    # The classifier runs in another thread; its gemini_call log must still name the request.
    seen: list[object] = []

    class RecordingLLM(FakeLLM):
        def generate_json(
            self, stage: str, system: str, contents: str, schema: type[Output], thinking: Thinking
        ) -> Output:
            seen.append(structlog.contextvars.get_contextvars().get("request_id"))
            return super().generate_json(stage, system, contents, schema, thinking)

    structlog.contextvars.bind_contextvars(request_id="req-1")
    try:
        pipeline.process_ticket("Harç?", "tr", no_database, RecordingLLM(LABELS, ANSWER))
    finally:
        structlog.contextvars.clear_contextvars()
    assert seen == ["req-1", "req-1"]  # the classifier and the answer call


# Live search of the university site when the documents do not cover the question (ADR 0024).
PAGE_CHUNK = CHUNK.model_copy(
    update={"id": "web#1", "doc": "web", "text": "Yatay geçiş\nKayıt silme başlatılır."}
)
SEARCHING = LABELS.model_copy(update={"search_terms": ["yatay geçiş"]})
UNCOVERED = Answer(evidence="", covered=False, reply="Bilmiyorum.", sources=[], general_help="")
FROM_PAGE = Answer(
    evidence="Kayıt silme başlatılır.",
    covered=True,
    reply="Silinir.",
    sources=["web#1"],
    general_help="",
)


class FakeSite:
    def __init__(self, pages: list[Chunk]) -> None:
        self.pages = pages
        self.calls: list[SiteQuery] = []

    def __call__(self, query: SiteQuery) -> list[Chunk]:
        self.calls.append(query)
        return self.pages


class TwoAnswersLLM(FakeLLM):
    """The first answer call gets `first`, the second (with the site's pages) gets `second`."""

    def __init__(self, labels: Classification, first: Answer, second: Answer) -> None:
        super().__init__(labels, first)
        self.queue = [first, second]

    def generate_json(
        self, stage: str, system: str, contents: str, schema: type[Output], thinking: Thinking
    ) -> Output:
        if schema is Answer:
            self.answers[Answer] = self.queue.pop(0)
        return super().generate_json(stage, system, contents, schema, thinking)


def answer_calls(llm: FakeLLM) -> list[str]:
    return [str(c["contents"]) for c in llm.calls if c["stage"] == "answer"]


def test_an_answer_from_a_strong_document_never_searches_the_site() -> None:
    site = FakeSite([PAGE_CHUNK])
    pipeline.process_ticket("Harç?", "tr", no_database, FakeLLM(SEARCHING, ANSWER), site)
    assert site.calls == []


def test_a_weak_match_searches_the_site_even_if_the_answer_says_covered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Live ticket #312: "covered", but too weak a match to show, so the student got nothing at all.
    monkeypatch.setattr(pipeline, "search", lambda *_args, **_kwargs: [(0.60, CHUNK)])
    site = FakeSite([PAGE_CHUNK])
    llm = TwoAnswersLLM(SEARCHING, ANSWER, FROM_PAGE)
    result = pipeline.process_ticket("Who gives the course?", "en", no_database, llm, site)
    assert len(site.calls) == 1
    assert result.answer == FROM_PAGE
    assert [reason.code for reason in result.decision.reasons] == ["web_source"]


def test_a_fact_the_documents_only_point_to_is_looked_up() -> None:
    # "When do the finals start?": the documents say where dates are published, not the date.
    pointer = ANSWER.model_copy(update={"look_up": True})
    site = FakeSite([PAGE_CHUNK])
    llm = TwoAnswersLLM(SEARCHING, pointer, FROM_PAGE)
    result = pipeline.process_ticket("When do finals start?", "en", no_database, llm, site)
    assert len(site.calls) == 1
    assert result.answer == FROM_PAGE


def test_a_good_answer_stays_automatic_when_the_pages_add_nothing() -> None:
    # The first answer was written before any page was read, so no page can have shaped it.
    pointer = ANSWER.model_copy(update={"look_up": True})
    llm = TwoAnswersLLM(SEARCHING, pointer, ANSWER)
    site = FakeSite([PAGE_CHUNK])
    result = pipeline.process_ticket("When do finals start?", "en", no_database, llm, site)
    assert result.answer == pointer
    assert "web_source" not in [reason.code for reason in result.decision.reasons]
    assert [chunk.id for _, chunk in result.hits] == [CHUNK.id]


def test_an_uncovered_question_searches_the_offices_site_and_answers_again_with_the_pages() -> None:
    site = FakeSite([PAGE_CHUNK])
    llm = TwoAnswersLLM(SEARCHING, UNCOVERED, FROM_PAGE)
    result = pipeline.process_ticket("Yatay geçiş?", "tr", no_database, llm, site)
    assert site.calls == [SiteQuery(terms=["yatay geçiş"], office="fees")]  # billing -> fees
    first, second = answer_calls(llm)
    assert "UNIVERSITY WEB PAGE" not in first
    assert "[web#1] UNIVERSITY WEB PAGE" in second
    assert result.answer == FROM_PAGE
    assert [chunk.id for _, chunk in result.hits] == [CHUNK.id, "web#1"]
    assert result.hits[0][0] == 0.8  # the documents' score still decides "weak match"


def test_no_page_found_keeps_the_first_answer_without_another_call() -> None:
    llm = TwoAnswersLLM(SEARCHING, UNCOVERED, FROM_PAGE)
    result = pipeline.process_ticket("VPN?", "tr", no_database, llm, FakeSite([]))
    assert len(answer_calls(llm)) == 1
    assert result.answer == UNCOVERED
    assert [chunk.id for _, chunk in result.hits] == [CHUNK.id]


def test_a_failure_after_the_first_answer_keeps_the_first_answer() -> None:
    # Reading the site's pages is an extra: a slow model there must not cost the whole ticket.
    class NoSecondAnswer(TwoAnswersLLM):
        def generate_json(
            self, stage: str, system: str, contents: str, schema: type[Output], thinking: Thinking
        ) -> Output:
            if schema is Answer and len(self.queue) == 1:
                raise NoModelAnswered("No model answered in time.")
            return super().generate_json(stage, system, contents, schema, thinking)

    llm = NoSecondAnswer(SEARCHING, UNCOVERED, FROM_PAGE)
    result = pipeline.process_ticket("Yatay geçiş?", "tr", no_database, llm, FakeSite([PAGE_CHUNK]))
    assert result.answer == UNCOVERED
    assert [chunk.id for _, chunk in result.hits] == [CHUNK.id]  # no page shaped this answer


def test_an_urgent_escalation_never_searches_the_site() -> None:
    urgent = SEARCHING.model_copy(update={"escalate": True, "priority": "urgent"})
    site = FakeSite([PAGE_CHUNK])
    pipeline.process_ticket(
        "Hesabım çalındı", "tr", no_database, TwoAnswersLLM(urgent, UNCOVERED, FROM_PAGE), site
    )
    assert site.calls == []


def test_a_general_question_never_searches_the_site() -> None:
    # "What is recursion?": no office's page can help, and the second model call would be wasted.
    other = SEARCHING.model_copy(update={"category": "other"})
    general = UNCOVERED.model_copy(update={"general_question": True})
    site = FakeSite([PAGE_CHUNK])
    pipeline.process_ticket(
        "What is recursion?", "en", no_database, TwoAnswersLLM(other, general, FROM_PAGE), site
    )
    assert site.calls == []


def test_the_unit_and_the_course_reach_the_search() -> None:
    labels = LABELS.model_copy(update={"unit": "Bilgisayar Mühendisliği", "course": "Fizik I"})
    site = FakeSite([])
    pipeline.process_ticket(
        "Who teaches it?", "en", no_database, TwoAnswersLLM(labels, UNCOVERED, FROM_PAGE), site
    )
    assert site.calls == [
        SiteQuery(terms=[], office="fees", unit="Bilgisayar Mühendisliği", course="Fizik I")
    ]


def test_no_search_words_means_no_site_search() -> None:
    site = FakeSite([PAGE_CHUNK])
    pipeline.process_ticket(
        "help", "en", no_database, TwoAnswersLLM(LABELS, UNCOVERED, FROM_PAGE), site
    )
    assert site.calls == []


def test_the_best_score_among_the_hits_decides_weak_match(monkeypatch: pytest.MonkeyPatch) -> None:
    # "Weak match" means "no rule the answer sees is close in meaning", whatever the hits' order
    # (a rejected ranking, ADR 0025, put a lower-scored rule first).
    keyword_first = CHUNK.model_copy(update={"id": "belgeler_hesaplar.tr#9"})
    monkeypatch.setattr(
        pipeline, "search", lambda *_args, **_kwargs: [(0.60, keyword_first), (0.80, CHUNK)]
    )
    result = pipeline.process_ticket("Harç?", "tr", no_database, FakeLLM(LABELS, ANSWER))
    assert result.top_score == 0.80
    assert "weak_match" not in [reason.code for reason in result.decision.reasons]


def test_a_page_that_is_not_cited_leaves_no_trace_in_what_the_student_sees() -> None:
    # The page is unchecked text: an answer that read it but does not say so is not used at all.
    tainted = UNCOVERED.model_copy(
        update={"reply": "from the page", "general_help": "from the page", "follow_up": "the page?"}
    )
    first = UNCOVERED.model_copy(update={"general_help": "Ask the office.", "follow_up": "Which?"})
    for second in (tainted, tainted.model_copy(update={"covered": True, "sources": [CHUNK.id]})):
        llm = TwoAnswersLLM(SEARCHING, first, second)
        result = pipeline.process_ticket(
            "Yatay geçiş?", "tr", no_database, llm, FakeSite([PAGE_CHUNK])
        )
        assert result.answer == first
        assert not result.decision.auto_send
        assert "web#1" in [chunk.id for _, chunk in result.hits]  # staff and evals see it was read


def test_beside_an_answer_from_a_page_the_advice_is_from_before_the_page() -> None:
    # Only the cited reply is labeled as unchecked; the advice and the question are not.
    first = UNCOVERED.model_copy(update={"general_help": "Ask the office.", "follow_up": "Which?"})
    second = FROM_PAGE.model_copy(
        update={"covered": False, "general_help": "from the page", "follow_up": "from the page?"}
    )
    llm = TwoAnswersLLM(SEARCHING, first, second)
    result = pipeline.process_ticket("Yatay geçiş?", "tr", no_database, llm, FakeSite([PAGE_CHUNK]))
    assert result.answer.reply == FROM_PAGE.reply
    assert (result.answer.general_help, result.answer.follow_up) == ("Ask the office.", "Which?")


def test_a_full_answer_from_a_page_drops_the_advice_for_the_unanswered_question() -> None:
    # Real run, 2026-12-30: "the programme is published", and below it "if it is not published yet".
    first = UNCOVERED.model_copy(update={"general_help": "Ask the office.", "follow_up": "Which?"})
    llm = TwoAnswersLLM(SEARCHING, first, FROM_PAGE)
    result = pipeline.process_ticket("Yatay geçiş?", "tr", no_database, llm, FakeSite([PAGE_CHUNK]))
    assert (result.answer.general_help, result.answer.follow_up) == ("", "")


def test_the_address_of_a_read_page_may_stand_in_the_reply() -> None:
    # Web set, 2026-12-31: "look at <the page we read>" was withheld as an unknown link.
    linked = FROM_PAGE.model_copy(update={"reply": f"Bakınız: {PAGE_CHUNK.url}"})
    llm = TwoAnswersLLM(SEARCHING, UNCOVERED, linked)
    result = pipeline.process_ticket("Yatay geçiş?", "tr", no_database, llm, FakeSite([PAGE_CHUNK]))
    assert [reason.code for reason in result.decision.reasons] == ["web_source"]
