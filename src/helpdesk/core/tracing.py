"""Tracing with OpenTelemetry (docs/decisions/0026): one trace per ticket, one span per step
(classify, search, answer, site search, each Gemini call), so a slow or failing ticket shows where
its time went and which model answered.

Off unless OTEL_ENDPOINT is set (e.g. a local Jaeger: make trace). Until then the API's no-op tracer
costs nothing and sends nothing. Same rule as the logs: NEVER put what a student wrote in a span.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Span, Status, StatusCode
from opentelemetry.util.types import AttributeValue

SERVICE_NAME = "bseu-helpdesk"

# A proxy: modules take it at import time, and it uses the real provider once configure() ran.
tracer = trace.get_tracer("helpdesk")


@contextmanager
def span(name: str, attributes: Mapping[str, AttributeValue] | None = None) -> Iterator[Span]:
    """A step of the current trace. On an error it keeps only the error's type, never its message
    or stack trace: a message can quote what the student wrote (same rule as the logs)."""
    with tracer.start_as_current_span(
        name, attributes=attributes, record_exception=False, set_status_on_exception=False
    ) as current:
        try:
            yield current
        except Exception as error:
            current.set_status(Status(StatusCode.ERROR, type(error).__name__))
            raise


def make_provider(endpoint: str) -> TracerProvider | None:
    """A provider that sends spans in the background to an OTLP/HTTP collector, or None when no
    endpoint is set. Batching keeps the export off the student's request."""
    if not endpoint:
        return None
    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE_NAME}))
    exporter = OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces")
    provider.add_span_processor(BatchSpanProcessor(exporter))
    return provider


def configure(endpoint: str) -> None:
    """Turn tracing on for this process, once (OpenTelemetry keeps the first provider)."""
    provider = make_provider(endpoint)
    if provider is not None:
        trace.set_tracer_provider(provider)
