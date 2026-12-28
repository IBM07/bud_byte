"""One OpenAI-compatible httpx adapter for every provider in ``chains.yaml``.

No provider SDKs (ADR 0002 / spec D1). All providers, Gemini's OpenAI-compat endpoint included,
take ``Authorization: Bearer``. Only ``message.content`` is used: gpt-oss and qwen may return
chain-of-thought in a separate ``reasoning`` field, and some models inline ``<think>...</think>``.
Unknown response fields (Gemini's ``extra_content``) are ignored.

Bodies and keys are never logged here; callers log provider/model/reason/latency only.
"""

from __future__ import annotations

import asyncio
import json
import re
import string
from collections.abc import AsyncIterator, Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict

from budbyte_api.llm.types import ChatMessage, Usage
from budbyte_api.settings import Settings


class ProviderSpec(BaseModel):
    """A ``providers:`` entry of chains.yaml."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    base_url: str
    key: str  # name of the Settings field holding the shared API key
    family: str  # model family; the judge chain must differ from the agent's first step
    own_keys: bool = True  # whether a user may bring their own key for this provider
    shared: bool = True  # whether our own key is used; False leaves it to people's own keys

    def resolve_base_url(self, settings: Settings) -> str | None:
        """Fill ``{settings_field}`` placeholders (Cloudflare's account id). None if unset."""
        values: dict[str, str] = {}
        for _, field_name, _, _ in string.Formatter().parse(self.base_url):
            if field_name is None:
                continue
            value: object = getattr(settings, field_name, None)
            if not isinstance(value, str) or not value:
                return None
            values[field_name] = value
        return self.base_url.format_map(values).rstrip("/")


# --- typed errors -------------------------------------------------------------------------


class ProviderError(Exception):
    """Base for adapter errors. ``reason`` is the short tag stored in ``Attempt.reason``."""

    reason = "error"


class RateLimited(ProviderError):  # noqa: N818 - name is part of the ticket contract
    reason = "429"

    def __init__(self, retry_after: float | None = None, limit: str | None = None) -> None:
        self.retry_after = retry_after
        self.limit = limit  # which one was hit: requests or tokens, per minute or per day
        super().__init__("rate limited")


class ServerError(ProviderError):
    def __init__(self, status: int) -> None:
        self.status = status
        self.reason = str(status)
        super().__init__(f"server error {status}")


class Timeout(ProviderError):  # noqa: N818
    reason = "timeout"


class ConnectFailed(ProviderError):  # noqa: N818
    reason = "connect_error"


class BadResponse(ProviderError):  # noqa: N818
    """Unparseable body, empty completion, or an unexpected 4xx (e.g. model gone)."""

    reason = "bad_response"

    def __init__(self, detail: str = "bad response", reason: str | None = None) -> None:
        if reason:
            self.reason = reason
        super().__init__(detail)


class AuthError(ProviderError):
    def __init__(self, status: int) -> None:
        self.status = status
        self.reason = str(status)
        super().__init__(f"auth error {status}")


# --- think-tag stripping ------------------------------------------------------------------

_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)
_OPEN, _CLOSE = "<think>", "</think>"


def strip_think(text: str) -> str:
    """Remove inline ``<think>...</think>`` blocks (and an unterminated trailing one)."""
    text = _THINK_BLOCK.sub("", text)
    start = text.find(_OPEN)
    if start != -1:
        text = text[:start]
    return text.strip()


class ThinkFilter:
    """Streaming version of :func:`strip_think` that copes with tags split across chunks."""

    def __init__(self) -> None:
        self._buf = ""
        self._in_think = False
        self._lstrip_next = False

    @staticmethod
    def _partial_suffix(text: str, tag: str) -> int:
        for n in range(min(len(tag) - 1, len(text)), 0, -1):
            if tag.startswith(text[-n:]):
                return n
        return 0

    def feed(self, chunk: str) -> str:
        self._buf += chunk
        out: list[str] = []
        while True:
            if self._in_think:
                end = self._buf.find(_CLOSE)
                if end == -1:
                    keep = self._partial_suffix(self._buf, _CLOSE)
                    self._buf = self._buf[len(self._buf) - keep :] if keep else ""
                    break
                self._buf = self._buf[end + len(_CLOSE) :]
                self._in_think = False
                self._lstrip_next = True
                continue
            start = self._buf.find(_OPEN)
            if start == -1:
                keep = self._partial_suffix(self._buf, _OPEN)
                emit = self._buf[: len(self._buf) - keep] if keep else self._buf
                self._buf = self._buf[len(emit) :]
                out.append(emit)
                break
            out.append(self._buf[:start])
            self._buf = self._buf[start + len(_OPEN) :]
            self._in_think = True
        text = "".join(out)
        if self._lstrip_next and text:
            text = text.lstrip()
            self._lstrip_next = text == ""
        return text

    def flush(self) -> str:
        rest = "" if self._in_think else self._buf
        self._buf = ""
        return rest


# --- adapter ------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ChatCompletion:
    text: str
    usage: Usage


def _retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("retry-after")
    if raw is None:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if value > 0 else None


LIMIT_TEXT_TIMEOUT_S = 2.0
_LIMIT = re.compile(r"\b(?:TPM|RPM|TPD|RPD)\b")


def _limit(response: httpx.Response) -> str | None:
    """The limit named in a 429 ("... on tokens per minute (TPM)"), never the message itself."""
    try:
        found = _LIMIT.search(response.text[:2000])
    except httpx.ResponseNotRead:  # a streamed answer nobody read
        return None
    return found.group(0) if found else None


def raise_for_status(response: httpx.Response) -> None:
    status = response.status_code
    if status < 400:
        return
    if status == 429:
        raise RateLimited(_retry_after(response), _limit(response))
    if status in (401, 403):
        raise AuthError(status)
    if status >= 500:
        raise ServerError(status)
    raise BadResponse(f"http {status}", reason=str(status))


async def _read_limit_text(response: httpx.Response) -> None:
    """Which limit it was, for the log only: a slow or broken body must not hide the 429."""
    with suppress(httpx.HTTPError, TimeoutError):
        async with asyncio.timeout(LIMIT_TEXT_TIMEOUT_S):
            await response.aread()


@contextmanager
def map_transport_errors() -> Generator[None]:
    try:
        yield
    except httpx.TimeoutException as exc:
        raise Timeout("timeout") from exc
    except httpx.TransportError as exc:
        raise ConnectFailed(type(exc).__name__) from exc


def _headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}


def _body(
    model: str,
    messages: list[ChatMessage],
    temperature: float,
    max_tokens: int,
    json_mode: bool,
    stream: bool,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if stream:
        body["stream"] = True
        body["stream_options"] = {"include_usage": True}
    return body


def _usage(raw: object) -> Usage | None:
    if not isinstance(raw, dict):
        return None
    data: dict[str, Any] = raw  # pyright: ignore[reportUnknownVariableType]
    prompt, completion = data.get("prompt_tokens"), data.get("completion_tokens")
    return Usage(
        prompt_tokens=prompt if isinstance(prompt, int) else 0,
        completion_tokens=completion if isinstance(completion, int) else 0,
    )


class OpenAICompatClient:
    """Stateless adapter; the shared ``httpx.AsyncClient`` is injected."""

    def __init__(self, http: httpx.AsyncClient, timeout: float) -> None:
        self._http = http
        self._timeout = timeout

    async def chat(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        messages: list[ChatMessage],
        temperature: float,
        max_tokens: int,
        json_mode: bool = False,
    ) -> ChatCompletion:
        with map_transport_errors():
            response = await self._http.post(
                f"{base_url}/chat/completions",
                headers=_headers(api_key),
                json=_body(model, messages, temperature, max_tokens, json_mode, stream=False),
                timeout=self._timeout,
            )
        raise_for_status(response)
        try:
            data: Any = response.json()
            content: Any = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise BadResponse("malformed completion") from exc
        if not isinstance(content, str):
            raise BadResponse("no content", reason="empty_response")
        text = strip_think(content)
        if not text:
            raise BadResponse("empty completion", reason="empty_response")
        return ChatCompletion(text=text, usage=_usage(data.get("usage")) or Usage())

    async def stream_chat(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        messages: list[ChatMessage],
        temperature: float,
        max_tokens: int,
    ) -> AsyncIterator[str | Usage]:
        """Yield text deltas (``str``) and, if the provider reports it, one final ``Usage``."""
        think = ThinkFilter()
        usage: Usage | None = None
        with map_transport_errors():
            async with self._http.stream(
                "POST",
                f"{base_url}/chat/completions",
                headers=_headers(api_key),
                json=_body(model, messages, temperature, max_tokens, False, stream=True),
                timeout=self._timeout,
            ) as response:
                if response.status_code == 429:
                    await _read_limit_text(response)
                raise_for_status(response)
                async for line in response.aiter_lines():
                    line = line.strip()
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    try:
                        chunk: Any = json.loads(payload)
                        choices: Any = chunk.get("choices") or []
                        delta: Any = choices[0].get("delta", {}).get("content") if choices else None
                    except (ValueError, AttributeError, IndexError, TypeError) as exc:
                        raise BadResponse("malformed stream chunk") from exc
                    usage = _usage(chunk.get("usage")) or usage
                    if isinstance(delta, str) and delta:
                        text = think.feed(delta)
                        if text:
                            yield text
        tail = think.flush()
        if tail:
            yield tail
        if usage is not None:
            yield usage

    async def probe(self, *, base_url: str, api_key: str, model: str) -> httpx.Response:
        """The smallest completion there is, to find out whether a key works."""
        body = _body(model, [{"role": "user", "content": "hi"}], 0.0, 1, False, False)
        with map_transport_errors():
            return await self._http.post(
                f"{base_url}/chat/completions",
                headers=_headers(api_key),
                json=body,
                timeout=self._timeout,
            )
