"""Tests for tracing (ADR 0026): spans are read from memory, nothing is sent anywhere."""

from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from fakes import CHUNK, FakeLLM
from harness import Api
from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from helpdesk.ai import gemini
from helpdesk.core import tracing
from helpdesk.domain.knowledge import Chunk
from helpdesk.domain.offices import OfficeId
from helpdesk.domain.outputs import Answer, Classification
from helpdesk.services import pipeline

TICKET = "Harç iadesi alabilir miyim? Numaram 2023123456."

# The global provider can be set only once per process: one in-memory exporter for this module.
EXPORTER = InMemorySpanExporter()
_provider = TracerProvider()
_provider.add_span_processor(SimpleSpanProcessor(EXPORTER))
trace.set_tracer_provider(_provider)

LABELS = Classification(
    reason="fee question", category="billing", priority="low", escalate=False, search_terms=["harç"]
)
ANSWER = Answer(
    evidence="Kayıt sildirince iade",
    covered=True,
    reply="Ödenmez.",
    sources=[CHUNK.id],
    general_help="",
)


@pytest.fixture
def traced(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    EXPORTER.clear()
    monkeypatch.setattr(pipeline, "search", lambda *_args, **_kwargs: [(0.8, CHUNK)])
    yield


def by_name() -> dict[str, ReadableSpan]:
    return {span.name: span for span in EXPORTER.get_finished_spans()}


def no_database() -> None:
    raise AssertionError("search is faked")


def test_no_endpoint_means_no_exporter() -> None:
    # Off by default (tests, Render): the API's no-op tracer costs nothing and sends nothing.
    assert tracing.make_provider("") is None
    assert tracing.make_provider("http://127.0.0.1:4318") is not None


def test_a_request_adds_no_spans_of_the_web_framework(traced: None, api: Api) -> None:
    # Only our own checked spans (ADR 0026): FastAPI's hold the whole query string.
    assert api.client.get("/api/auth/options").status_code == 200
    assert api.client.get("/api/staff/tickets?q=2023123456").status_code == 401
    assert by_name() == {}


def test_a_ticket_is_one_trace_with_a_span_per_step(traced: None) -> None:
    pipeline.process_ticket(TICKET, "tr", no_database, FakeLLM(LABELS, ANSWER))  # type: ignore[arg-type]
    found = by_name()
    assert {"ticket", "classify", "search", "answer"} <= found.keys()
    root = found["ticket"]
    for step in ("classify", "search", "answer"):  # the classifier runs in another thread
        parent = found[step].parent
        assert parent is not None and root.context is not None
        assert parent.span_id == root.context.span_id
    assert root.attributes is not None
    assert root.attributes["helpdesk.category"] == "billing"
    assert root.attributes["helpdesk.auto_send"] is True
    assert root.attributes["helpdesk.ticket_length"] == len(TICKET)


def test_no_span_holds_what_the_student_wrote(traced: None) -> None:
    pipeline.process_ticket(TICKET, "tr", no_database, FakeLLM(LABELS, ANSWER))  # type: ignore[arg-type]
    values = [
        str(value)
        for span in EXPORTER.get_finished_spans()
        for value in (span.attributes or {}).values()
    ]
    assert values
    assert not any("2023123456" in value or "iadesi" in value for value in values)
    assert not any("harç" in value.casefold() for value in values)  # not even the search words


class TwoAnswers(FakeLLM):
    def __init__(self) -> None:
        super().__init__(LABELS, ANSWER.model_copy(update={"covered": False, "sources": []}))
        self.later = ANSWER

    def generate_json(self, stage, system, contents, schema, thinking):  # type: ignore[no-untyped-def]
        result = super().generate_json(stage, system, contents, schema, thinking)
        if schema is Answer:
            self.answers[Answer] = self.later
        return result


def page_site(terms: list[str], office: OfficeId) -> list[Chunk]:
    return [CHUNK.model_copy(update={"id": "web#1", "doc": "web"})]


def test_an_uncovered_ticket_shows_the_site_search_and_the_second_answer(
    traced: None,
) -> None:
    pipeline.process_ticket(TICKET, "tr", no_database, TwoAnswers(), page_site)  # type: ignore[arg-type]
    found = by_name()
    assert {"site_search", "answer_with_pages"} <= found.keys()
    assert found["site_search"].attributes == {"helpdesk.office": "fees", "helpdesk.pages": 1}
    assert found["ticket"].attributes is not None
    assert found["ticket"].attributes["helpdesk.web_pages"] == 1


def test_each_gemini_call_names_its_model_and_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    EXPORTER.clear()
    usage = SimpleNamespace(
        prompt_token_count=100, candidates_token_count=20, thoughts_token_count=5
    )
    response = SimpleNamespace(usage_metadata=usage)
    client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **_kw: response))
    monkeypatch.setattr(gemini, "get_client", lambda: client)
    monkeypatch.setattr(gemini, "estimated_cost", lambda _usage: 0.0)
    gemini.generate("answer", TICKET, gemini.NO_AFC, "gemini-x")
    (span,) = EXPORTER.get_finished_spans()
    assert span.name == "gemini_call"
    assert span.attributes == {
        "gen_ai.request.model": "gemini-x",
        "helpdesk.stage": "answer",
        "gen_ai.usage.input_tokens": 100,
        "gen_ai.usage.output_tokens": 20,
    }


def test_a_failed_step_records_only_the_error_type(traced: None) -> None:
    # An error message can quote what the student wrote (a validation error repeats the model's
    # output, which may echo the ticket): like the logs, a span keeps only the error's type.
    class Broken(FakeLLM):
        def generate_json(self, stage, system, contents, schema, thinking):  # type: ignore[no-untyped-def]
            if schema is Answer:
                raise ValueError(f"bad output: {TICKET}")
            return super().generate_json(stage, system, contents, schema, thinking)

    with pytest.raises(ValueError):
        pipeline.process_ticket(TICKET, "tr", no_database, Broken(LABELS, ANSWER))  # type: ignore[arg-type]
    for span in EXPORTER.get_finished_spans():
        assert not span.events  # no "exception" event with the message and stack trace
        assert "2023123456" not in str(span.status.description)
    found = by_name()
    assert found["answer"].status.description == "ValueError"
    assert found["ticket"].status.description == "ValueError"
