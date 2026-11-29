"""Record/replay gateways so evals run offline in CI (spec: "Evals").

A cassette is a JSONL file; each line maps a request digest to a recorded `LLMResult`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import AsyncIterator
from dataclasses import asdict
from pathlib import Path
from typing import Any

from budbyte_api.llm.types import (
    LLMGateway,
    LLMRequest,
    LLMResult,
    StreamDone,
    StreamEvent,
    TextDelta,
    Usage,
)


class CassetteMiss(Exception):  # noqa: N818 - reads better as a domain name
    def __init__(self, digest: str, req: LLMRequest) -> None:
        self.digest = digest
        super().__init__(
            f"cassette miss for task={req.task!r} digest={digest}; "
            "re-record with `just eval-record` (live provider calls)"
        )


def request_digest(req: LLMRequest) -> str:
    """sha256 of canonical (task, messages, response_model name, temperature, max_tokens)."""
    canonical = {
        "task": req.task,
        "messages": [{"role": m["role"], "content": m["content"]} for m in req.messages],
        "response_model": req.response_model.__name__ if req.response_model else None,
        "temperature": req.temperature,
        "max_tokens": req.max_tokens,
    }
    blob = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _result_to_json(result: LLMResult) -> dict[str, Any]:
    data = asdict(result)
    data["parsed"] = result.parsed.model_dump(mode="json") if result.parsed is not None else None
    return data


def _result_from_json(data: dict[str, Any], req: LLMRequest) -> LLMResult:
    parsed = None
    if data.get("parsed") is not None and req.response_model is not None:
        parsed = req.response_model.model_validate(data["parsed"])
    return LLMResult(
        text=data["text"],
        parsed=parsed,
        provider=data["provider"],
        model=data["model"],
        tier=data["tier"],
        usage=Usage(**data["usage"]),
        latency_ms=data["latency_ms"],
        cached=data.get("cached", False),
    )


def _load(path: Path) -> dict[str, dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return entries
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            entries[row["digest"]] = row["result"]
    return entries


class CassetteGateway:
    """Replays recorded results. A missing cassette file behaves like an empty one."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._entries = _load(path)

    async def complete(self, req: LLMRequest) -> LLMResult:
        digest = request_digest(req)
        data = self._entries.get(digest)
        if data is None:
            raise CassetteMiss(digest, req)
        return _result_from_json(data, req)

    def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        async def gen() -> AsyncIterator[StreamEvent]:
            result = await self.complete(req)
            yield TextDelta(result.text)
            yield StreamDone(result)

        return gen()

    async def validate_key(self, provider: str, api_key: str) -> bool:
        raise NotImplementedError("CassetteGateway does not validate keys")


class RecordingGateway:
    """Wraps a live gateway and appends every result to the cassette (stable key order)."""

    def __init__(self, inner: LLMGateway, path: Path) -> None:
        self.inner = inner
        self.path = path
        self._seen = set(_load(path))

    def _record(self, req: LLMRequest, result: LLMResult) -> None:
        digest = request_digest(req)
        if digest in self._seen:
            return
        self._seen.add(digest)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        row = {"digest": digest, "task": req.task, "result": _result_to_json(result)}
        with self.path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")

    async def complete(self, req: LLMRequest) -> LLMResult:
        result = await self.inner.complete(req)
        self._record(req, result)
        return result

    def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        async def gen() -> AsyncIterator[StreamEvent]:
            async for event in self.inner.stream(req):
                if isinstance(event, StreamDone):
                    self._record(req, event.result)
                yield event

        return gen()

    async def validate_key(self, provider: str, api_key: str) -> bool:
        raise NotImplementedError("RecordingGateway does not validate keys")
