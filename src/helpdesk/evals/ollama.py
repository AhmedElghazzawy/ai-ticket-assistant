"""Ask a free model on this computer, through Ollama's own API. For the evals only (ADR 0027).

It lives in evals/, the top layer, so the live API can never import it (tests/test_architecture.py).
The address is fixed to this computer and cloud models are refused: no ticket leaves the machine.

API: https://docs.ollama.com/api/chat, /capabilities/structured-outputs, /capabilities/thinking.
"""

import time
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from helpdesk.ai.provider import Output, Thinking
from helpdesk.core.logs import get_logger

logger = get_logger(__name__)

URL = "http://127.0.0.1:11434"
# Ollama's default is 4k tokens on a computer with less than 24 GB. The classifier prompt alone is
# 3.1-3.4k, and a thinking model wrote 2.8k more for one ticket (measured 2026-12-23), so the room
# must be asked for.
NUM_CTX = 16_384
# A thinking model needs minutes per ticket here; this only ends a reply that hangs.
TIMEOUT_SECONDS = 1800.0


class OllamaUnusable(RuntimeError):
    """The server, the model or our request is wrong: every ticket would fail, so the run stops."""


class NoValidAnswer(RuntimeError):
    """This one ticket got no usable answer. The message never repeats the ticket or the reply."""


class Message(BaseModel):
    content: str = ""
    thinking: str | None = None


class ChatReply(BaseModel):
    message: Message
    done_reason: str | None = None
    prompt_eval_count: int | None = None
    eval_count: int | None = None


class OllamaProvider:
    """The LLMProvider for one local model. Creating it checks the server and loads the model, so a
    run fails before its first ticket, and loading is not counted in that ticket's seconds."""

    def __init__(self, model: str, client: httpx.Client | None = None) -> None:
        self.model = model if ":" in model.rsplit("/", 1)[-1] else f"{model}:latest"
        if self.model.endswith("cloud"):
            raise OllamaUnusable(f"{self.model} is a cloud model; only local models are measured")
        # trust_env=False: a proxy set in the environment must not carry tickets off this computer.
        self.client = client or httpx.Client(base_url=URL, timeout=TIMEOUT_SECONDS, trust_env=False)
        self.think: bool | str = False
        self.replies_with_thinking = 0
        self.version = self._call("GET", "/api/version")["version"]
        self.build = self._installed_build()
        shown = self._call("POST", "/api/show", {"model": self.model})
        if shown.get("remote_host"):
            raise OllamaUnusable(f"{self.model} runs in the cloud; only local models are measured")
        supported = shown.get("thinking") or {}
        self.thinking_values: list[bool | str] = supported.get(
            "values", ["thinking" in shown.get("capabilities", [])]
        )
        self._call("POST", "/api/chat", self._chat_body([]))  # no messages: only loads the model

    def _send(self, method: str, path: str, body: dict[str, Any] | None = None) -> httpx.Response:
        try:
            return self.client.request(method, path, json=body)
        except httpx.ReadTimeout:
            raise NoValidAnswer(f"no reply within {TIMEOUT_SECONDS:.0f} s") from None
        except httpx.TransportError as error:
            raise OllamaUnusable(
                f"no Ollama server at {URL} ({type(error).__name__}); start it with: ollama serve"
            ) from error

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """A set-up request (it holds no ticket): any error means the run cannot start."""
        try:
            response = self._send(method, path, body)
        except NoValidAnswer as error:
            raise OllamaUnusable(f"{path} for {self.model}: {error}") from None
        if response.is_error:
            raise OllamaUnusable(f"{path} failed for {self.model}: {_error_text(response)}")
        data: dict[str, Any] = response.json()
        return data

    def _installed_build(self) -> dict[str, Any]:
        """The entry of `ollama list` for this model: its digest says exactly which build answered."""
        models: list[dict[str, Any]] = self._call("GET", "/api/tags")["models"]
        for entry in models:
            if entry["name"] == self.model:
                return entry
        names = ", ".join(entry["name"] for entry in models) or "none"
        raise OllamaUnusable(f"{self.model} is not installed (installed: {names})")

    def _chat_body(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": messages,
            "stream": False,
            # Sampling stays at the model's own defaults, as for Gemini.
            "options": {"num_ctx": NUM_CTX},
            # Without these Ollama silently cuts a prompt that does not fit, or drops its start
            # while answering, and still returns valid JSON (seen with a 2k context, 2026-12-23).
            "truncate": False,
            "shift": False,
        }

    def _think(self, wanted: Thinking) -> bool | str:
        """The wanted level if the model has it, else simply on, else off."""
        return wanted if wanted in self.thinking_values else any(self.thinking_values)

    def generate_json(
        self, stage: str, system: str, contents: str, schema: type[Output], thinking: Thinking
    ) -> Output:
        self.think = self._think(thinking)
        body = self._chat_body(
            [{"role": "system", "content": system}, {"role": "user", "content": contents}]
        ) | {"format": schema.model_json_schema(), "think": self.think}
        started = time.perf_counter()
        response = self._send("POST", "/api/chat", body)
        if response.is_client_error:  # our request is wrong, e.g. a prompt longer than the context
            raise OllamaUnusable(f"{self.model} refused the request: {_error_text(response)}")
        if response.is_error:
            raise NoValidAnswer(f"Ollama answered with status {response.status_code}")
        reply = ChatReply.model_validate(response.json())
        self.replies_with_thinking += bool(reply.message.thinking)
        logger.info(
            "ollama_call",
            stage=stage,
            model=self.model,
            ms=round((time.perf_counter() - started) * 1000),
            input_tokens=reply.prompt_eval_count,
            output_tokens=reply.eval_count,  # thinking included
            done_reason=reply.done_reason,
        )
        if reply.done_reason != "stop":
            raise NoValidAnswer(f"the reply was cut off (done_reason: {reply.done_reason})")
        try:
            return schema.model_validate_json(reply.message.content)
        except ValidationError as error:
            kinds = ", ".join(sorted({e["type"] for e in error.errors()}))
        # Outside the except block, so the pydantic error (it quotes the reply) is not attached.
        raise NoValidAnswer(f"the reply does not match the schema ({kinds})")

    def thinking_used(self) -> str:
        """What really happened, for the saved result: "HIGH" is only claimed by a model that has it."""
        if not self.replies_with_thinking:
            return "NONE"
        return self.think.upper() if isinstance(self.think, str) else "ON"

    def details(self) -> dict[str, Any]:
        """What the saved result needs to name this exact model and setup."""
        return {
            "ollama_version": self.version,
            "digest": self.build["digest"],
            "parameter_size": self.build["details"]["parameter_size"],
            "quantization": self.build["details"]["quantization_level"],
            "num_ctx": NUM_CTX,
            "replies_with_thinking": self.replies_with_thinking,
        }


def _error_text(response: httpx.Response) -> str:
    try:
        return str(response.json()["error"])
    except (ValueError, KeyError, TypeError):
        return f"status {response.status_code}"
