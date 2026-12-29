"""The only module that calls a language model."""

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Protocol

import httpx
from pydantic import BaseModel, Field, ValidationError

from groundwork.config import ModelSettings
from groundwork.spotlight import with_note


class ModelError(Exception):
    """The local model runtime failed or returned something unusable."""


class ModelTimeout(ModelError):
    """One model call took longer than allowed."""


class UnreadableReply(ModelError):
    """The runtime works, but it couldn't read the tool call that the model wrote."""


# The raw text of every fixed-format answer while `recording_answers` is open (D-043). Kept with
# the private check record for diagnosis; never logged, never parsed again, never shown.
_ANSWERS: ContextVar[list[dict[str, Any]] | None] = ContextVar("answers", default=None)


@contextmanager
def recording_answers() -> Iterator[list[dict[str, Any]]]:
    """Collect the raw fixed-format answers given inside the block, in order."""
    found: list[dict[str, Any]] = []
    token = _ANSWERS.set(found)
    try:
        yield found
    finally:
        _ANSWERS.reset(token)


def _record(schema: type[BaseModel], content: str, valid: bool) -> None:
    if (found := _ANSWERS.get()) is not None:
        found.append({"kind": schema.__name__, "content": content, "valid": valid})


class ToolCall(BaseModel):
    name: str
    arguments: Any = Field(default_factory=dict)


class ModelReply(BaseModel):
    content: str = ""
    thinking: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    prompt_tokens: int = 0
    output_tokens: int = 0
    truncated: bool = False
    # Why a reply has no usable tool call although the model tried: "unreadable" (the runtime
    # couldn't read the call it wrote) or "malformed" (a choice that isn't valid JSON).
    problem: str = ""


class ChatModel(Protocol):
    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], timeout_s: float
    ) -> ModelReply: ...


class JsonModel(Protocol):
    def ask_json[T: BaseModel](
        self,
        messages: list[dict[str, Any]],
        schema: type[T],
        timeout_s: float,
        max_tokens: int = 1_024,
        temperature: float = 0.0,
    ) -> T: ...


class OllamaModel:
    def __init__(self, settings: ModelSettings, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        # trust_env=False: never send source text through a configured proxy.
        self._http = httpx.Client(base_url=settings.base_url, transport=transport, trust_env=False)

    def problem(self) -> str | None:
        """Why the model can't be used right now, or None."""
        try:
            models = self._http.get("/api/tags", timeout=3).raise_for_status().json()["models"]
        except (httpx.HTTPError, ValueError, KeyError):
            return "The local model isn't running. Start it with scripts/start-ollama.ps1."
        if self.settings.name not in [m.get("name") for m in models]:
            return f"The model {self.settings.name} isn't installed."
        return None

    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], timeout_s: float
    ) -> ModelReply:
        s = self.settings
        sampling = {"temperature": s.temperature, "top_p": s.top_p, "top_k": s.top_k}
        request = {"messages": messages, "tools": tools}
        started = time.monotonic()
        body = self._post(request, sampling, timeout_s)
        spent = 0
        if body.get("done_reason") == "length" and not body["message"].get("tool_calls"):
            # It thought in circles until its output was full. The same question without thinking
            # gives an action.
            spent = body.get("eval_count") or 0
            if (left := timeout_s - (time.monotonic() - started)) > 1:
                body = self._post(request | {"think": False}, sampling, left)
        message = body["message"]
        try:
            calls = [
                ToolCall(name=c["function"]["name"], arguments=c["function"].get("arguments") or {})
                for c in message.get("tool_calls") or []
            ]
        except (KeyError, TypeError) as error:
            raise ModelError(f"{type(error).__name__}: {error}") from error
        return ModelReply(
            content=message.get("content") or "",
            thinking=message.get("thinking") or "",
            tool_calls=calls,
            prompt_tokens=body.get("prompt_eval_count") or 0,
            output_tokens=spent + (body.get("eval_count") or 0),
            truncated=body.get("done_reason") == "length",
        )

    def choose(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], timeout_s: float
    ) -> ModelReply:
        """One tool call, in a format constrained to the given tools and their arguments (D-041).

        Used once after a reply without a valid tool call. Ollama 0.40.22 accepts a JSON schema
        beside the tools; the answer is then JSON in the content, never a native tool call, so
        the runtime's tool-call parser isn't involved. Thinking is off, as when a reply is cut
        off. The arguments are still checked by the toolbox like any other call.
        """
        s = self.settings
        schema = {
            "anyOf": [
                {
                    "type": "object",
                    "properties": {
                        "tool": {"const": t["function"]["name"]},
                        "arguments": t["function"]["parameters"],
                    },
                    "required": ["tool", "arguments"],
                }
                for t in tools
            ]
        }
        sampling = {"temperature": s.temperature, "top_p": s.top_p, "top_k": s.top_k}
        request = {"messages": messages, "tools": tools, "format": schema, "think": False}
        body = self._post(request, sampling, timeout_s)
        message = body["message"]
        common = {
            "content": message.get("content") or "",
            "prompt_tokens": body.get("prompt_eval_count") or 0,
            "output_tokens": body.get("eval_count") or 0,
            "truncated": body.get("done_reason") == "length",
        }
        try:
            choice = json.loads(common["content"])
            call = ToolCall(name=choice["tool"], arguments=choice["arguments"])
            if not isinstance(call.name, str) or not isinstance(call.arguments, dict):
                raise TypeError("not a tool call")
        except (ValueError, KeyError, TypeError, ValidationError):
            return ModelReply(**common, problem="malformed")
        return ModelReply(**common, tool_calls=[call])

    def ask_json[T: BaseModel](
        self,
        messages: list[dict[str, Any]],
        schema: type[T],
        timeout_s: float,
        max_tokens: int = 1_024,
        temperature: float = 0.0,
    ) -> T:
        """Ask for an answer in a fixed format, by default as repeatably as the model allows.

        Thinking is off: it made these short checks many times slower.
        """
        schema_json = inline_refs(schema.model_json_schema())
        request = {"messages": messages, "format": schema_json, "think": False}
        sampling: dict[str, Any] = {"temperature": temperature, "num_predict": max_tokens}
        if temperature:
            sampling |= {"top_p": self.settings.top_p, "top_k": self.settings.top_k}
        body = self._post(request, sampling, timeout_s)
        content = str((body.get("message") or {}).get("content") or "")
        try:
            answer = schema.model_validate_json(content)
        except ValidationError as error:
            _record(schema, content, valid=False)
            raise ModelError("the answer doesn't have the required format") from error
        _record(schema, content, valid=True)
        return answer

    def _post(
        self, request: dict[str, Any], sampling: dict[str, Any], timeout_s: float
    ) -> dict[str, Any]:
        s = self.settings
        payload = {
            "model": s.name,
            "stream": False,
            "think": s.think,
            "keep_alive": "10m",
            "options": {
                "num_ctx": s.num_ctx,
                "num_predict": s.max_output_tokens,
                "presence_penalty": 0.0,
                "seed": s.seed,
                **sampling,
            },
            **request,
        }
        payload["messages"] = with_note(payload["messages"])  # D-040, only with spotlighting on
        try:
            response = self._http.post(
                "/api/chat", json=payload, timeout=min(timeout_s, s.call_timeout_s)
            )
            response.raise_for_status()
            body = response.json()
            if not isinstance(body["message"], dict):
                raise TypeError("the reply has no message")
            return body
        except httpx.TimeoutException as error:
            raise ModelTimeout("the model call timed out") from error
        except httpx.ConnectError as error:
            raise ModelError(
                "The local model isn't running. Start it with scripts/start-ollama.ps1."
            ) from error
        except httpx.HTTPStatusError as error:
            detail = error.response.text[:300]
            if error.response.status_code == 500 and "syntax error" in detail.lower():
                raise UnreadableReply(f"HTTP 500: {detail}") from error
            raise ModelError(f"HTTP {error.response.status_code}: {detail}") from error
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            raise ModelError(f"{type(error).__name__}: {error}") from error


def inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Small models handle a flat schema better than one with $defs."""
    definitions = schema.pop("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(definitions[node["$ref"].rsplit("/", 1)[-1]])
            return {
                k: walk(v) for k, v in node.items() if not (k == "title" and isinstance(v, str))
            }
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    schema.pop("description", None)
    return walk(schema)
