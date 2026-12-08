"""Thin Claude client: structured (JSON-schema) and free-text completions with
prompt caching, per-model thinking/effort settings and usage accounting.

Notes on the Claude 5.x API (checked 2026-10):

* Structured output uses ``output_config.format`` (GA, no beta header). Forced
  ``tool_choice`` is rejected on Opus/Sonnet 5.5, so we don't rely on it.
* ``temperature``/``top_p``/``top_k`` are never sent: the 1.x SDK doesn't accept them, and API
  version 2026-10-21 (the 2.x SDK's) answers 400 to any of them.
* Thinking: Haiku 5.5 may disable it; Sonnet 5.5 uses ``between_tools`` as its
  cheapest mode; Opus 5.5 always thinks (omit the param).
* Strict schemas allow at most 24 optional and 16 union-typed fields, so the
  wire schemas in :mod:`voicestream.brain.schema` make every field required.
* The API also limits the size of the grammar a schema compiles to, and doesn't publish that limit
  ("The compiled grammar is too large", "Schema is too complex for compilation"). A schema it refuses
  so is asked for in the prompt instead, checked by pydantic (:meth:`ClaudeLLM.structured`): the
  end-of-meeting notes are written all the same (in 0.7.0 they became basic notes).
* A 400 is logged once, by the caller, in plain words (:func:`api_message`): the client logging
  it too showed two banners for one problem, each with the SDK's raw JSON (0.7.0).
"""

from __future__ import annotations

import base64
import json
import logging
import re
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from ..costs import TokenUsage

log = logging.getLogger(__name__)

M = TypeVar("M", bound=BaseModel)
Block = dict[str, Any]
UsageHook = Callable[[TokenUsage], Any]


class LLMError(RuntimeError):
    """The model call failed in a way the caller should handle (skip / fall back)."""


class LLMUnavailable(LLMError):
    """No credentials / SDK; permanent for this process."""


class LLMRejected(LLMError):
    """Claude answered 400: a bug, or a parameter or schema the model doesn't take. A retry gets the same
    answer. ``api_message`` is what the API said, for the callers that act on it."""

    def __init__(self, text: str, api_message: str) -> None:
        super().__init__(text)
        self.api_message = api_message


SCHEMA_TOO_COMPLEX = re.compile(r"grammar is too large|too complex for compilation", re.IGNORECASE)
"""The API's words when a JSON schema compiles to a grammar over its size limit."""


def api_message(exc: BaseException) -> str:
    """An API error in plain words: the API's own message (``str(exc)`` is the SDK's "Error code: 400 -"
    and the raw JSON of the body), then the HTTP status and the request id that Anthropic's support asks for."""
    body = getattr(exc, "body", None)
    error = body.get("error") if isinstance(body, dict) else None
    said = error.get("message") if isinstance(error, dict) else None
    said = " ".join(str(said or getattr(exc, "message", "") or exc).split())
    status, request_id = getattr(exc, "status_code", None), getattr(exc, "request_id", None)
    ref = ", ".join(x for x in (f"HTTP {status}" if status else "", f"request {request_id}" if request_id else "") if x)
    return f"{said} [{ref}]" if ref else said


def json_instructions(schema: type[BaseModel]) -> str:
    """The answer's format, said in the prompt, for a schema the API can't compile (see :meth:`ClaudeLLM.structured`)."""
    from anthropic import transform_schema

    return (
        "Answer with one JSON object and nothing else: no text before or after it, no code fence. It must follow "
        "this JSON schema, with every property present:\n"
        f"<json_schema>\n{json.dumps(transform_schema(schema), ensure_ascii=False)}\n</json_schema>"
    )


def json_object(raw: str) -> Any:
    """The JSON object in an answer that no schema held: a code fence or a line around it is skipped."""
    start = raw.find("{")
    if start < 0:
        raise json.JSONDecodeError("no JSON object", raw, 0)
    return json.JSONDecoder().raw_decode(raw, start)[0]


def text_block(text: str, cache: bool = False) -> Block:
    block: Block = {"type": "text", "text": text}
    if cache:
        block["cache_control"] = {"type": "ephemeral"}
    return block


def image_block(data: bytes, media_type: str = "image/jpeg") -> Block:
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": media_type, "data": base64.standard_b64encode(data).decode()},
    }


class LLM(ABC):
    def __init__(self, on_usage: UsageHook | None = None) -> None:
        self.on_usage = on_usage

    @abstractmethod
    async def structured(
        self,
        *,
        model: str,
        system: str,
        content: Sequence[Block],
        schema: type[M],
        max_tokens: int = 4096,
        effort: str | None = "low",
        usage_hook: UsageHook | None = None,
    ) -> M: ...

    @abstractmethod
    async def complete(
        self,
        *,
        model: str,
        system: str,
        content: Sequence[Block],
        max_tokens: int = 4096,
        effort: str | None = "low",
        usage_hook: UsageHook | None = None,
    ) -> str: ...

    async def aclose(self) -> None:
        pass

    def _report(self, usage: TokenUsage, hook: UsageHook | None = None) -> None:
        """Send ``usage`` to the call's own ``usage_hook`` if it has one (agent runs are billed to the
        agent budget, not the extraction one), else to ``on_usage``."""
        hook = hook or self.on_usage
        if hook:
            try:
                hook(usage)
            except Exception:  # pragma: no cover
                log.exception("usage hook failed")


def model_params(model: str, effort: str | None) -> dict[str, Any]:
    """Cheapest sensible thinking/effort settings for the model family."""
    m = model.lower()
    params: dict[str, Any] = {}
    ver = re.search(r"claude-[a-z]+-(\d+)", m)
    is_5x = bool(ver) and int(ver.group(1)) >= 5
    if effort and is_5x:
        params["output_config"] = {"effort": effort}
    if not is_5x:
        return params
    if "haiku-5" in m:
        if effort in ("low", "medium", "high", None):
            params["thinking"] = {"type": "disabled"}
    elif "sonnet-5" in m:
        if effort in ("low", "medium", "high", None):
            params["thinking"] = {"type": "between_tools"}
    # Opus / Fable 5.x: thinking is always on; omit the parameter.
    return params


MIN_TOKENS_PER_S = 40
"""The slowest output speed a call is given time for: a long answer (the end-of-meeting notes) takes
minutes, and a timeout cut there turned the notes into basic ones (0.5.0)."""


def call_timeout(timeout: float, max_tokens: int) -> float:
    """Seconds a call may take: the client's timeout, or the time to write ``max_tokens`` at
    :data:`MIN_TOKENS_PER_S` when that is longer."""
    return max(timeout, max_tokens / MIN_TOKENS_PER_S)


class ClaudeLLM(LLM):
    def __init__(
        self,
        api_key: str | None = None,
        on_usage: UsageHook | None = None,
        max_retries: int = 4,
        timeout: float = 90.0,
        client: Any = None,
    ) -> None:
        super().__init__(on_usage)
        self.timeout = timeout
        self.prompted_schemas: set[type[BaseModel]] = set()
        """Schemas the API refused to compile: asked for in the prompt from then on, without a failed request first."""
        if client is not None:
            self.client = client
            return
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - it's a core dependency
            raise LLMUnavailable("the 'anthropic' package is not installed") from exc
        import os

        key = api_key or os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
        if not key:
            raise LLMUnavailable("ANTHROPIC_API_KEY is not set")
        self.client = anthropic.AsyncAnthropic(api_key=key, max_retries=max_retries, timeout=timeout)

    async def aclose(self) -> None:
        close = getattr(self.client, "close", None)
        if close is not None:
            try:
                await close()
            except Exception:  # pragma: no cover
                pass

    async def _create(self, **kwargs: Any) -> Any:
        try:
            import anthropic
        except ImportError:  # pragma: no cover
            anthropic = None  # type: ignore[assignment]
        try:
            return await self.client.messages.create(**kwargs)
        except Exception as exc:
            if anthropic is None or not isinstance(exc, anthropic.APIError):
                raise
            said = api_message(exc)
            if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
                raise LLMUnavailable(f"Claude authentication failed: {said}") from exc
            if getattr(exc, "status_code", None) == 402:
                raise LLMUnavailable(f"Claude billing error: {said}") from exc
            if isinstance(exc, anthropic.BadRequestError):
                # a bug or a parameter the model doesn't take: not retried. Not logged here: the caller
                # logs it with what it means for you ("writing basic notes"), and one problem is one banner
                raise LLMRejected(f"Claude rejected the request: {said}", said) from exc
            raise LLMError(f"{type(exc).__name__}: {said}") from exc

    def _account(self, model: str, resp: Any, hook: UsageHook | None) -> None:
        usage = getattr(resp, "usage", None)
        if usage is not None:
            self._report(TokenUsage.from_anthropic(model, usage), hook)

    @staticmethod
    def _text_of(resp: Any) -> str:
        return "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", None) == "text")

    async def structured(
        self,
        *,
        model: str,
        system: str,
        content: Sequence[Block],
        schema: type[M],
        max_tokens: int = 4096,
        effort: str | None = "low",
        usage_hook: UsageHook | None = None,
    ) -> M:
        """The answer as ``schema``: held to it by the API's structured outputs, or, for a schema the API
        refuses to compile (:data:`SCHEMA_TOO_COMPLEX`), asked for in the prompt and checked here. The
        system prompt and ``content`` stay the same either way, so the prompt cache serves them."""
        from anthropic import transform_schema

        params = model_params(model, effort)
        effort_config = params.pop("output_config", None)
        request: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "system": [text_block(system, cache=True)],
            "timeout": call_timeout(self.timeout, max_tokens),
            **params,
        }
        if schema not in self.prompted_schemas:
            output_config = {**(effort_config or {}),
                             "format": {"type": "json_schema", "schema": transform_schema(schema)}}
            try:
                resp = await self._create(**request, messages=[{"role": "user", "content": list(content)}],
                                          output_config=output_config)
            except LLMRejected as exc:
                if not SCHEMA_TOO_COMPLEX.search(exc.api_message):
                    raise
                # not a banner: the answer still comes, only its format is said in the prompt now
                log.info("Claude can't compile the %s schema (%s); asking for it in the prompt from now on",
                         schema.__name__, exc.api_message)
                self.prompted_schemas.add(schema)
            else:
                return self._parsed(model, resp, usage_hook, schema, json.loads)
        if effort_config:
            request["output_config"] = effort_config
        resp = await self._create(
            **request, messages=[{"role": "user", "content": [*content, text_block(json_instructions(schema))]}]
        )
        return self._parsed(model, resp, usage_hook, schema, json_object)

    def _parsed(self, model: str, resp: Any, hook: UsageHook | None, schema: type[M], load: Callable[[str], Any]) -> M:
        self._account(model, resp, hook)
        stop = getattr(resp, "stop_reason", None)
        if stop == "refusal":
            raise LLMError(f"model refused: {getattr(resp, 'stop_details', None)}")
        if stop == "max_tokens":
            raise LLMError("structured output truncated (max_tokens); raise brain.max_output_tokens")
        raw = self._text_of(resp)
        try:
            return schema.model_validate(load(raw))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise LLMError(f"invalid structured output: {exc}; got {raw[:300]!r}") from exc

    async def complete(
        self,
        *,
        model: str,
        system: str,
        content: Sequence[Block],
        max_tokens: int = 4096,
        effort: str | None = "low",
        usage_hook: UsageHook | None = None,
    ) -> str:
        resp = await self._create(
            model=model,
            max_tokens=max_tokens,
            system=[text_block(system, cache=True)],
            messages=[{"role": "user", "content": list(content)}],
            timeout=call_timeout(self.timeout, max_tokens),
            **model_params(model, effort),
        )
        self._account(model, resp, usage_hook)
        if getattr(resp, "stop_reason", None) == "refusal":
            raise LLMError("model refused")
        return self._text_of(resp).strip()


class ScriptedLLM(LLM):
    """Test double: returns queued responses (objects/dicts/strings) and records calls."""

    def __init__(self, responses: Sequence[Any] = (), on_usage: UsageHook | None = None) -> None:
        super().__init__(on_usage)
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def _next(self) -> Any:
        if not self.responses:
            raise LLMError("ScriptedLLM: no responses left")
        nxt = self.responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    async def structured(  # type: ignore[override]
        self, *, model, system, content, schema, max_tokens=4096, effort="low", usage_hook=None
    ):
        self.calls.append({"kind": "structured", "model": model, "system": system, "content": list(content), "schema": schema})
        self._report(TokenUsage(model=model, input_tokens=1000, output_tokens=100), usage_hook)
        nxt = self._next()
        if callable(nxt) and not isinstance(nxt, BaseModel):
            nxt = nxt(self.calls[-1])
        if isinstance(nxt, BaseModel):
            return nxt if isinstance(nxt, schema) else schema.model_validate(nxt.model_dump())
        return schema.model_validate(nxt)

    async def complete(self, *, model, system, content, max_tokens=4096, effort="low", usage_hook=None):  # type: ignore[override]
        self.calls.append({"kind": "complete", "model": model, "system": system, "content": list(content)})
        self._report(TokenUsage(model=model, input_tokens=1000, output_tokens=100), usage_hook)
        nxt = self._next()
        if callable(nxt):
            nxt = nxt(self.calls[-1])
        return str(nxt)
