"""Tests for the local-model adapter of the evals. HTTP is faked: no Ollama server is needed."""

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
import structlog

from helpdesk.domain.outputs import Classification
from helpdesk.evals.ollama import NUM_CTX, URL, NoValidAnswer, OllamaProvider, OllamaUnusable

LABELS = {
    "reason": "Rule 4.",
    "category": "billing",
    "priority": "high",
    "escalate": True,
    "search_terms": ["iade"],
}
TICKET = "SECRET TICKET TEXT"


def chat_reply(content: str = json.dumps(LABELS), **changes: Any) -> dict[str, Any]:
    reply = {
        "message": {"role": "assistant", "content": content},
        "done_reason": "stop",
        "prompt_eval_count": 3093,
        "eval_count": 60,
    }
    return reply | changes


class FakeOllama:
    """The five endpoints the adapter uses, with one installed model. Records the chat requests."""

    def __init__(
        self,
        thinking: list[Any] | None = None,
        answer: Callable[[], httpx.Response] | None = None,
        show: dict[str, Any] | None = None,
        load: httpx.Response | None = None,
    ) -> None:
        self.show = {"thinking": {"values": thinking or [False]}} if show is None else show
        self.answer = answer or (lambda: httpx.Response(200, json=chat_reply()))
        self.load = load or httpx.Response(200, json=chat_reply("", done_reason="load"))
        self.paths: list[str] = []
        self.chats: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.40.16"})
        if request.url.path == "/api/tags":
            details = {"parameter_size": "4.0B", "quantization_level": "Q4_K_M"}
            return httpx.Response(
                200,
                json={"models": [{"name": "m:4b", "digest": "abc", "details": details}]},
            )
        if request.url.path == "/api/show":
            return httpx.Response(200, json=self.show)
        body = json.loads(request.content)
        if not body["messages"]:
            return self.load
        self.chats.append(body)
        return self.answer()


def provider(server: Callable[[httpx.Request], httpx.Response], model: str = "m:4b") -> Any:
    client = httpx.Client(base_url=URL, transport=httpx.MockTransport(server))
    return OllamaProvider(model, client)


def ask(llm: OllamaProvider) -> Classification:
    return llm.generate_json("classify", "RULEBOOK", TICKET, Classification, "high")


def test_the_request_asks_for_the_schema_and_never_for_a_cut_prompt() -> None:
    server = FakeOllama()
    assert ask(provider(server)) == Classification.model_validate(LABELS)

    [body] = server.chats
    assert body["model"] == "m:4b"
    assert body["stream"] is False
    assert body["format"] == Classification.model_json_schema()
    # Ollama's own context (4k on this Mac) would silently drop most of the rulebook.
    assert body["options"] == {"num_ctx": NUM_CTX}
    assert (body["truncate"], body["shift"]) == (False, False)
    assert body["messages"] == [
        {"role": "system", "content": "RULEBOOK"},
        {"role": "user", "content": TICKET},
    ]


def test_the_server_is_always_this_computer() -> None:
    assert httpx.URL(URL).host == "127.0.0.1"


@pytest.mark.parametrize(
    ("values", "sent", "recorded"),
    [
        ([False], False, "NONE"),  # llama3.2: cannot think
        ([True], True, "ON"),  # qwen3: can only be on, has no levels
        ([False, True], True, "ON"),
        (["low", "medium", "high"], "high", "HIGH"),  # e.g. gpt-oss: the level we asked for
    ],
)
def test_thinking_is_what_the_model_supports(values: list[Any], sent: Any, recorded: str) -> None:
    message = {"content": json.dumps(LABELS), "thinking": "Hmm" if sent else ""}
    server = FakeOllama(values, lambda: httpx.Response(200, json=chat_reply(message=message)))
    llm = provider(server)
    ask(llm)
    assert server.chats[0]["think"] == sent
    assert llm.thinking_used("high") == recorded


def test_thinking_that_was_asked_for_but_never_came_is_not_claimed() -> None:
    llm = provider(FakeOllama([True]))  # the fake reply has no thinking text
    ask(llm)
    assert llm.thinking_used("high") == "NONE"
    assert llm.details()["replies_with_thinking"] == 0


@pytest.mark.parametrize(
    ("capabilities", "sent"), [(["completion"], False), (["completion", "thinking"], True)]
)
def test_a_model_without_thinking_metadata_is_judged_by_its_capabilities(
    capabilities: list[str], sent: bool
) -> None:
    server = FakeOllama(show={"capabilities": capabilities})
    ask(provider(server))
    assert server.chats[0]["think"] is sent


def test_the_result_can_name_the_exact_model_build() -> None:
    details = provider(FakeOllama()).details()
    assert details == {
        "ollama_version": "0.40.16",
        "digest": "abc",
        "parameter_size": "4.0B",
        "quantization": "Q4_K_M",
        "num_ctx": NUM_CTX,
        "replies_with_thinking": 0,
    }


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (httpx.Response(200, json=chat_reply(done_reason="length")), "cut off"),
        (httpx.Response(200, json=chat_reply("")), "schema"),
        (httpx.Response(200, json=chat_reply('{"reason": "' + TICKET)), "schema"),
        (httpx.Response(200, json=chat_reply(json.dumps(LABELS | {"priority": TICKET}))), "schema"),
        (httpx.Response(500, json={"error": TICKET}), "500"),
    ],
)
def test_a_bad_reply_is_one_failed_ticket_and_never_repeats_its_text(
    answer: httpx.Response, message: str
) -> None:
    llm = provider(FakeOllama(answer=lambda: answer))
    with structlog.testing.capture_logs() as logs, pytest.raises(NoValidAnswer) as caught:
        ask(llm)
    assert message in str(caught.value)
    assert TICKET not in f"{caught.value}{logs}"
    assert caught.value.__cause__ is None  # pydantic's own error quotes the model's reply


def test_a_very_slow_reply_is_one_failed_ticket() -> None:
    def too_slow() -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    with pytest.raises(NoValidAnswer, match="no reply"):
        ask(provider(FakeOllama(answer=too_slow)))


def test_a_prompt_that_does_not_fit_stops_the_run() -> None:
    error = "request (20000 tokens) exceeds the available context size (16384 tokens)"
    llm = provider(FakeOllama(answer=lambda: httpx.Response(400, json={"error": error})))
    with pytest.raises(OllamaUnusable, match="exceeds the available context size"):
        ask(llm)


def test_a_server_that_dies_during_the_run_stops_it() -> None:
    def gone() -> httpx.Response:
        raise httpx.RemoteProtocolError("closed")

    with pytest.raises(OllamaUnusable, match="ollama serve"):
        ask(provider(FakeOllama(answer=gone)))


def test_no_server_is_a_clear_error() -> None:
    def refused(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(OllamaUnusable, match="ollama serve"):
        provider(refused)


def test_a_model_that_is_not_installed_is_a_clear_error() -> None:
    with pytest.raises(OllamaUnusable, match=r"nope:1b is not installed.*m:4b"):
        provider(FakeOllama(), "nope:1b")


def test_a_model_that_cannot_be_loaded_stops_before_the_first_ticket() -> None:
    too_big = httpx.Response(500, json={"error": "model requires more system memory"})
    with pytest.raises(OllamaUnusable, match="more system memory"):
        provider(FakeOllama(load=too_big))


@pytest.mark.parametrize("model", ["gpt-oss:cloud", "gpt-oss:120b-cloud"])
def test_a_cloud_model_is_refused_before_any_request(model: str) -> None:
    server = FakeOllama()
    with pytest.raises(OllamaUnusable, match="cloud"):
        provider(server, model)
    assert server.paths == []


def test_a_local_name_for_a_remote_model_is_refused() -> None:
    server = FakeOllama(show={"remote_host": "https://ollama.com:443"})
    with pytest.raises(OllamaUnusable, match="cloud"):
        provider(server)
    assert server.chats == []


def test_a_model_that_hangs_while_loading_stops_the_run() -> None:
    def server(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    with pytest.raises(OllamaUnusable, match="no reply"):
        provider(server)


def test_a_name_without_a_tag_means_latest() -> None:
    with pytest.raises(OllamaUnusable, match="hf.co/org/m:latest is not installed"):
        provider(FakeOllama(), "hf.co/org/m")
