"""Logs: useful fields for every ticket, a request ID, and NEVER the student's words."""

import json
import os
import subprocess
import sys
from collections.abc import MutableMapping
from types import SimpleNamespace
from typing import Any, NoReturn

import pytest
from fakes import fake_result
from fastapi.testclient import TestClient
from google.genai import errors, types
from harness import Api
from structlog.testing import capture_logs

from helpdesk.ai import gemini
from helpdesk.ai.gemini import estimated_cost
from helpdesk.api.app import create_app
from helpdesk.core.settings import AppSettings, GeminiSettings

SECRET = "Benim adım Ayşe Yılmaz, TC 12345678901, harç iade edilir mi?"  # personal data


def send(api: Api, **headers: str) -> tuple[list[MutableMapping[str, Any]], str]:
    """Send SECRET through the API (fake pipeline); return the log entries and the request ID."""
    api.use_pipeline(lambda *args: fake_result(auto_send=False))
    with capture_logs() as logs:
        response = api.ask(SECRET, headers=headers)
    return logs, response.headers["x-request-id"]


def test_a_missing_model_key_is_named_at_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    # Without it every question fails; the log must say which setting is missing, never a value.
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_MODEL", "some-model")
    with capture_logs() as logs:
        create_app(AppSettings(_env_file=None))
    [line] = [entry for entry in logs if entry["event"] == "model_settings_invalid"]
    assert line["settings"] == ["GEMINI_API_KEY"] and line["log_level"] == "error"
    assert "some-model" not in str(logs)


def test_a_failed_model_call_says_which_model_and_why(monkeypatch: pytest.MonkeyPatch) -> None:
    # Two lost questions on 2026-12-26 could not be explained: the log named no model and no code.
    def refuse(**_kwargs: object) -> NoReturn:
        raise errors.ClientError(429, {"error": {"code": 429, "message": SECRET}})

    client = SimpleNamespace(models=SimpleNamespace(generate_content=refuse))
    monkeypatch.setattr(gemini, "get_client", lambda: client)
    with capture_logs() as logs, pytest.raises(errors.ClientError):
        gemini.generate("answer", SECRET, types.GenerateContentConfig(), "some-model")
    [line] = logs
    assert line["event"] == "gemini_call_failed" and line["model"] == "some-model"
    assert line["stage"] == "answer" and line["code"] == 429 and line["ms"] >= 0
    assert line["error_type"] == "ClientError" and "Ayşe" not in str(line)


def test_ticket_created_has_the_decision_but_not_the_text(api: Api) -> None:
    logs, _ = send(api)
    [created] = [entry for entry in logs if entry["event"] == "ticket_created"]
    assert created["auto_send"] is False and created["reasons"] == ["escalation", "urgent"]
    assert created["office"] == "fees" and created["text_length"] == len(SECRET)
    assert all("Ayşe" not in str(entry) and "12345678901" not in str(entry) for entry in logs)


def test_every_request_gets_an_id(api: Api) -> None:
    logs, request_id = send(api)
    [request] = [entry for entry in logs if entry["event"] == "request"]
    assert request["status"] == 200 and request["path"] == "/api/tickets"
    assert len(request_id) == 12


def test_a_safe_incoming_request_id_is_kept_and_an_unsafe_one_replaced(
    api: Api,
) -> None:
    assert send(api, **{"X-Request-ID": "abc-123"})[1] == "abc-123"
    unsafe = 'x FAKE LOG LINE {"event": "hacked"}'  # an attempt to forge log content
    replaced = send(api, **{"X-Request-ID": unsafe})[1]
    assert replaced != unsafe and len(replaced) == 12  # our own ID instead


def test_a_crash_logs_the_error_type_but_not_its_message(api: Api) -> None:
    def broken(*args: object) -> NoReturn:
        raise ValueError(f"model output echoed: {SECRET}")

    api.use_pipeline(broken)
    with capture_logs() as logs:
        api.ask(SECRET)
    [failed] = [entry for entry in logs if entry["event"] == "pipeline_failed"]
    assert failed["error_type"] == "ValueError"
    assert all("Ayşe" not in str(entry) for entry in logs)


def test_refused_input_never_comes_back_so_it_cannot_reach_the_log(api: Api) -> None:
    # A broken character (half of an emoji) made the 422 answer itself crash, because it repeats the
    # input; the server then logged the crash together with the student's text (2026-12-24).
    client = TestClient(api.app, raise_server_exceptions=False)
    code = "a-secret-ticket-code"
    for path, body in (
        ("/api/tickets", {"text": SECRET + "\ud800", "language": "tr"}),
        ("/api/tickets/lookup", {"ticket_id": 1, "code": code + "\ud800"}),
        ("/api/tickets", {"text": SECRET * 100, "language": "tr"}),  # only too long
    ):
        response = client.post(
            path, content=json.dumps(body), headers={"Content-Type": "application/json"}
        )
        assert response.status_code == 422
        [problem] = response.json()["detail"]
        assert problem.keys() == {"loc", "msg", "type"}  # which field and why, never the value
        assert "Ayşe" not in response.text and code not in response.text


def test_cost_estimate_uses_the_official_prices(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setattr(gemini, "get_gemini_settings", lambda: GeminiSettings(_env_file=None))
    usage = types.GenerateContentResponseUsageMetadata(
        prompt_token_count=1000, candidates_token_count=200, thoughts_token_count=300
    )
    # 1000 input x $0.30/M + (200 output + 300 thinking) x $2.50/M = $0.00155
    assert estimated_cost(usage) == pytest.approx(0.00155)


def test_loggers_made_before_configure_still_write_json() -> None:
    # Bug we hit: llm.py and retrieval.py create their logger while being imported, before api.py
    # calls configure(); a non-lazy logger kept structlog's default (plain text) format.
    # A fresh Python process, so this test does not depend on what other tests configured.
    code = (
        "from helpdesk.core import logs; early = logs.get_logger('early'); logs.configure('json'); "
        "early.info('gemini_call', ms=1)"
    )
    env = {**os.environ, "LOG_FORMAT": "json", "PYTHONPATH": "src"}
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    line = json.loads(result.stdout or result.stderr)
    assert line["event"] == "gemini_call" and line["module"] == "early"


def test_logging_is_configured_once_per_process() -> None:
    # Bug we hit while adding create_app: every new app reconfigured logging, and loggers already
    # in use kept the old configuration. The first call wins; later calls change nothing.
    code = (
        "from helpdesk.core import logs; logs.configure('json'); logs.configure('console'); "
        "logs.get_logger('x').info('second_call_ignored')"
    )
    env = {**os.environ, "PYTHONPATH": "src"}
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert json.loads(result.stdout or result.stderr)["event"] == "second_call_ignored"
