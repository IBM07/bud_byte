"""Record/replay gateways so evals run offline in CI (spec: "Evals").

A cassette is a JSONL file; each line maps a request digest to a recorded `LLMResult`.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import AsyncIterator
from dataclasses import asdict
from pathlib import Path
from typing import Any

from budbyte_api.llm.types import (
    EmbeddingUnavailable,
    EmbedResult,
    LLMGateway,
    LLMRequest,
    LLMResult,
    RerankUnavailable,
    StreamDone,
    StreamEvent,
    TextDelta,
    Usage,
)
from budbyte_api.queue import Lane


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


def _partial(path: Path) -> Path:
    return path.with_name(path.name + ".partial")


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
        self._used: set[str] = set()

    async def complete(self, req: LLMRequest) -> LLMResult:
        digest = request_digest(req)
        data = self._entries.get(digest)
        if data is None:
            raise CassetteMiss(digest, req)
        self._used.add(digest)
        return _result_from_json(data, req)

    def prune(self) -> int:
        """Rewrite the cassette with only the entries this replay used; returns rows dropped.

        Recording appends, so every prompt change leaves unreachable rows behind. Only call
        after replaying the full set (split "all"), or rows for other splits are lost.
        """
        if not self.path.exists():
            return 0
        kept: list[str] = []
        dropped = 0
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            if json.loads(line)["digest"] in self._used:
                kept.append(line)
            else:
                dropped += 1
        # Not the ``.partial`` name: an unfinished recording may be waiting there.
        pruned = self.path.with_name(self.path.name + ".pruned.partial")
        pruned.write_text("".join(line + "\n" for line in kept), encoding="utf-8", newline="\n")
        os.replace(pruned, self.path)
        return dropped

    def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        async def gen() -> AsyncIterator[StreamEvent]:
            result = await self.complete(req)
            yield TextDelta(result.text)
            yield StreamDone(result)

        return gen()

    async def validate_key(self, provider: str, api_key: str) -> bool:
        raise NotImplementedError("CassetteGateway does not validate keys")

    async def embed(self, texts: list[str], *, user_id: str | None, lane: Lane) -> EmbedResult:
        raise EmbeddingUnavailable("CassetteGateway has no embeddings")

    async def rerank(self, query: str, texts: list[str], *, user_id: str | None) -> list[float]:
        raise RerankUnavailable("CassetteGateway has no reranker")


class RecordingGateway:
    """Wraps a live gateway and writes every result to the cassette (stable key order).

    A request whose digest is already known gets the known answer, never a fresh live one:
    later requests are built from earlier answers (route -> companion section), so record and
    replay must agree. ``fresh=True`` (a full re-record) writes a new file, so the cassette never
    keeps rows the current prompts can no longer reach; it takes the old one's place with
    ``commit``, once it is complete. ``fresh=False`` (a partial split) adds to the file and
    reuses its answers.
    """

    def __init__(self, inner: LLMGateway, path: Path, *, fresh: bool = True) -> None:
        self.inner = inner
        self.path = path
        self.partial = _partial(path)
        self._target = self.partial if fresh else path
        self._known: dict[str, dict[str, Any]] = {} if fresh else _load(path)
        self._failed: set[str] = set()
        path.parent.mkdir(parents=True, exist_ok=True)
        if fresh:
            self.partial.write_text("", encoding="utf-8")

    @property
    def unanswered(self) -> int:
        """Requests that failed and were not answered later either."""
        return len(self._failed - self._known.keys())

    @property
    def pending(self) -> bool:
        """Whether a full recording waits for ``commit``."""
        return self._target == self.partial and self.partial.exists()

    def commit(self) -> None:
        """The recording is complete: it replaces the old one."""
        if self.pending:
            os.replace(self.partial, self.path)

    def _record(self, req: LLMRequest, result: LLMResult) -> None:
        digest = request_digest(req)
        data = _result_to_json(result)
        self._known[digest] = data
        row = {"digest": digest, "task": req.task, "result": data}
        with self._target.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")

    def _replay(self, req: LLMRequest) -> LLMResult | None:
        data = self._known.get(request_digest(req))
        return None if data is None else _result_from_json(data, req)

    async def complete(self, req: LLMRequest) -> LLMResult:
        known = self._replay(req)
        if known is not None:
            return known
        try:
            result = await self.inner.complete(req)
        except Exception:
            self._failed.add(request_digest(req))
            raise
        self._record(req, result)
        return result

    def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        async def gen() -> AsyncIterator[StreamEvent]:
            known = self._replay(req)
            if known is not None:
                yield TextDelta(known.text)
                yield StreamDone(known)
                return
            try:
                async for event in self.inner.stream(req):
                    if isinstance(event, StreamDone):
                        self._record(req, event.result)
                    yield event
            except Exception:
                self._failed.add(request_digest(req))
                raise

        return gen()

    async def validate_key(self, provider: str, api_key: str) -> bool:
        raise NotImplementedError("RecordingGateway does not validate keys")

    async def embed(self, texts: list[str], *, user_id: str | None, lane: Lane) -> EmbedResult:
        return await self.inner.embed(texts, user_id=user_id, lane=lane)

    async def rerank(self, query: str, texts: list[str], *, user_id: str | None) -> list[float]:
        return await self.inner.rerank(query, texts, user_id=user_id)
