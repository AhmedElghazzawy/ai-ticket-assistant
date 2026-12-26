"""The web API behind the student chat page and the staff console.

Run: make serve     (uvicorn helpdesk.api.app:create_app --factory --reload)
     then open http://127.0.0.1:8000

create_app() is an "app factory": it builds a new app from its settings and services. Production
calls it once; each test calls it with its own database schema and a fake pipeline.
"""

import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from functools import partial
from importlib.metadata import version
from pathlib import Path

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool
from pydantic import ValidationError
from starlette.middleware.body_limit import RequestBodyLimitMiddleware

from helpdesk.ai.gemini import GeminiProvider
from helpdesk.api.deps import LazyPool, Services
from helpdesk.api.routers import login, staff, tickets, web
from helpdesk.core import tracing
from helpdesk.core.logs import configure, get_logger
from helpdesk.core.paths import ROOT
from helpdesk.core.settings import AppSettings, get_app_settings, get_gemini_settings
from helpdesk.retrieval.search import load_index, open_synced_pool
from helpdesk.retrieval.site import SiteSearch
from helpdesk.services.errors import AssistantUnavailable, Conflict, NotFound
from helpdesk.services.pipeline import Pipeline, process_ticket
from helpdesk.storage.db import Connection

logger = get_logger(__name__)
# The built React app (cd frontend && npm run build). FastAPI serves it, so one server runs everything.
DIST_DIR = ROOT / "frontend" / "dist"
# The longest allowed text, a staff reply of 5000 characters, needs at most 60 KB as JSON.
MAX_BODY_BYTES = 100_000
SAFE_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{1,64}")


async def log_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """One log line per request, and a request ID that ties together every log line it causes.
    A caller may send its own X-Request-ID; it is only accepted if it looks harmless."""
    given = request.headers.get("x-request-id", "")
    request_id = given if SAFE_REQUEST_ID.fullmatch(given) else uuid.uuid4().hex[:12]
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)
    started = time.perf_counter()
    response = await call_next(request)
    logger.info(
        "request",
        method=request.method,
        path=request.url.path,  # the path only: query strings can hold search text
        status=response.status_code,
        ms=round((time.perf_counter() - started) * 1000),
    )
    response.headers["X-Request-ID"] = request_id
    return response


async def security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Three rules for the browser: no other site may show our pages in a frame (a hidden staff page
    under a fake button), a file is only what its Content-Type says, and after the first visit over
    HTTPS it never asks over plain HTTP again (browsers ignore this one on a local http:// address)."""
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


# A refused use case becomes an HTTP answer here, once, in FastAPI's usual {"detail": ...} shape.
ERROR_STATUS: dict[type[Exception], int] = {NotFound: 404, Conflict: 409, AssistantUnavailable: 503}


async def use_case_error(_: Request, error: Exception) -> Response:
    return JSONResponse({"detail": str(error)}, status_code=ERROR_STATUS[type(error)])


async def refused_input(_: Request, error: Exception) -> Response:
    """What is wrong with the input, never the input itself. FastAPI's own answer repeats it, and a
    broken character then crashes that answer and puts what the student wrote in the server's log."""
    assert isinstance(error, RequestValidationError)
    problems = [{key: problem[key] for key in ("loc", "msg", "type")} for problem in error.errors()]
    return JSONResponse({"detail": problems}, status_code=422)


def check_model_settings() -> None:
    """Say at startup which model setting is missing or wrong (its name, never its value). The app
    still starts: the staff console and "Taleplerim" work without a model."""
    try:
        get_gemini_settings()
    except ValidationError as error:
        names = [str(problem["loc"][0]).upper() for problem in error.errors()]
        logger.error("model_settings_invalid", settings=names)


def create_app(
    settings: AppSettings | None = None,
    *,
    pipeline: Pipeline | None = None,
    open_pool: Callable[[], ConnectionPool[Connection]] = open_synced_pool,
    dist_dir: Path = DIST_DIR,
) -> FastAPI:
    """Build the app. Every argument has the production default (the pipeline: Gemini); tests
    pass their own."""
    settings = settings or get_app_settings()  # a bad setting stops the app here, before serving
    configure(settings.log_format)
    tracing.configure(settings.otel_endpoint)  # off unless OTEL_ENDPOINT is set (ADR 0026)
    if pipeline is None:
        check_model_settings()
    load_index()  # fail at startup, not on the first ticket, if the search index is out of date
    services = Services(
        settings=settings,
        pipeline=pipeline
        or partial(process_ticket, llm=GeminiProvider(live=True), site=SiteSearch()),
        pool=LazyPool(open_pool),
        dist_dir=dist_dir,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        services.pool.close()  # give the database connections back when the server stops

    app = FastAPI(
        title="BŞEÜ Helpdesk Assistant",
        version=version("ai-ticket-assistant"),
        lifespan=lifespan,
        # Short operation IDs ("staff_list", not "staff_list_api_staff_tickets_get"), so the
        # generated frontend functions get clean names (FastAPI's advice for client generation).
        generate_unique_id_function=lambda route: route.name,
        # Only our own spans, which never hold what a person typed: FastAPI's hold the whole query,
        # e.g. what staff search for (ADR 0026).
        telemetry={"tracing": False, "metrics": False, "logs": False},
    )
    app.state.services = services
    app.add_middleware(RequestBodyLimitMiddleware, max_body_size=MAX_BODY_BYTES)
    app.middleware("http")(security_headers)
    app.middleware("http")(log_requests)  # added last, so it is the outermost: it logs every answer
    for error_type in ERROR_STATUS:
        app.add_exception_handler(error_type, use_case_error)
    app.add_exception_handler(RequestValidationError, refused_input)
    for router in (tickets.router, login.router, staff.router, web.router):  # web last: catch-all
        app.include_router(router)
    return app
