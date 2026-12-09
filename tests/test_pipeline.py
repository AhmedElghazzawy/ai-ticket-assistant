"""Tests for the whole pipeline with every AI call faked (no Gemini calls, no database)."""

import threading
from contextlib import AbstractContextManager

import pytest
import structlog
from fakes import CHUNK, FakeLLM
from pydantic import BaseModel

from helpdesk.ai.provider import Output, Thinking
from helpdesk.domain.knowledge import Chunk
from helpdesk.domain.offices import OfficeId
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

    with pytest.raises(TimeoutError):  # the API turns this into "not available right now"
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


# Live search of the university site when the documents miss (docs/decisions/0024).
PAGE_CHUNK = CHUNK.model_copy(
    update={"id": "web#1", "doc": "web", "text": "Yatay geçiş\nKayıt silme başlatılır."}
)
SEARCHING = LABELS.model_copy(update={"search_terms": ["yatay geçiş"]})


class FakeSite:
    def __init__(self, pages: list[Chunk]) -> None:
        self.pages = pages
        self.calls: list[tuple[list[str], str]] = []

    def __call__(self, terms: list[str], office: OfficeId) -> list[Chunk]:
        self.calls.append((terms, office))
        return self.pages


def weak_search(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pipeline, "search", lambda *_args, **_kwargs: [(0.30, CHUNK)])


def test_a_good_document_match_never_searches_the_site() -> None:
    site = FakeSite([PAGE_CHUNK])
    pipeline.process_ticket("Harç?", "tr", no_database, FakeLLM(SEARCHING, ANSWER), site)
    assert site.calls == []


def test_a_weak_match_searches_the_offices_site_and_the_answer_sees_the_pages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    weak_search(monkeypatch)
    site = FakeSite([PAGE_CHUNK])
    llm = FakeLLM(SEARCHING, ANSWER)
    result = pipeline.process_ticket("Yatay geçiş?", "tr", no_database, llm, site)
    assert site.calls == [(["yatay geçiş"], "fees")]  # billing -> the fees office's site
    answer_call = next(c for c in llm.calls if c["stage"] == "answer")
    assert "[web#1] UNIVERSITY WEB PAGE" in str(answer_call["contents"])
    assert [chunk.id for _, chunk in result.hits] == [CHUNK.id, "web#1"]
    assert result.hits[0][0] == 0.30  # the documents' score still decides "weak match"


def test_an_urgent_escalation_never_searches_the_site(monkeypatch: pytest.MonkeyPatch) -> None:
    weak_search(monkeypatch)
    urgent = SEARCHING.model_copy(update={"escalate": True, "priority": "urgent"})
    site = FakeSite([PAGE_CHUNK])
    pipeline.process_ticket("Hesabım çalındı", "tr", no_database, FakeLLM(urgent, ANSWER), site)
    assert site.calls == []


def test_no_search_words_means_no_site_search(monkeypatch: pytest.MonkeyPatch) -> None:
    weak_search(monkeypatch)
    site = FakeSite([PAGE_CHUNK])
    pipeline.process_ticket("help", "en", no_database, FakeLLM(LABELS, ANSWER), site)
    assert site.calls == []
