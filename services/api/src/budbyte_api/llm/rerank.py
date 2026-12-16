"""Rerankers (ADR 0008): Cloudflare Workers AI bge-reranker-base in production, fakes elsewhere.

A cross-encoder reads the message and each memory together and returns a relevance score in
[0, 1]. Unlike bge-small cosine (unrelated text still scores ~0.6-0.75), that score is meaningful
on its own, so ambient recall can use it as a cut-off. One model, no fallback: a failure surfaces
as ``RerankUnavailable`` and ambient recall then shows nothing. Texts are never logged.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Any, Protocol

import httpx

from budbyte_api.llm.providers import BadResponse, map_transport_errors, raise_for_status

MAX_QUERY_CHARS = 1000  # a chat message; bge-reranker-base reads 512 tokens for query + passage
MAX_CONTEXT_CHARS = 500  # a memory is at most 500 chars by schema
RERANK_TIMEOUT_SECONDS = 3.0  # interactive path: better no ambient memories than a slow reply
_CF_RUN = "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"


class Reranker(Protocol):
    provider: str
    model: str

    async def rerank(self, query: str, texts: list[str]) -> list[float]:
        """One score in [0, 1] per text, in the order of ``texts``."""
        ...


class CloudflareReranker:
    """Native ``/ai/run/{model}`` endpoint. The reply is ``result.response: [{id, score}]``,
    sorted best first, where ``id`` indexes ``contexts`` and ``score`` is already a sigmoid."""

    def __init__(self, http: httpx.AsyncClient, account_id: str, token: str, model: str) -> None:
        self._http = http
        self._url = _CF_RUN.format(account_id=account_id, model=model)
        self._token = token
        self.provider = "cloudflare"
        self.model = model

    async def rerank(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        with map_transport_errors():
            response = await self._http.post(
                self._url,
                headers={"Authorization": f"Bearer {self._token}"},
                json={
                    "query": query[:MAX_QUERY_CHARS],
                    "contexts": [{"text": t[:MAX_CONTEXT_CHARS]} for t in texts],
                },
                timeout=RERANK_TIMEOUT_SECONDS,
            )
        raise_for_status(response)
        try:
            payload: Any = response.json()
        except ValueError as exc:
            raise BadResponse("rerank: not json") from exc
        return _aligned(payload, len(texts))


def _aligned(payload: Any, expected: int) -> list[float]:
    try:
        ok = payload["success"] is True
        rows = payload["result"]["response"]
    except (KeyError, TypeError) as exc:
        raise BadResponse("rerank: unexpected body") from exc
    if not ok or not isinstance(rows, list):
        raise BadResponse("rerank: unexpected body")
    scores: dict[int, float] = {}
    for row in rows:  # pyright: ignore[reportUnknownVariableType]
        try:
            idx, score = row["id"], row["score"]  # pyright: ignore[reportUnknownVariableType]
        except (KeyError, TypeError) as exc:
            raise BadResponse("rerank: unexpected row") from exc
        if isinstance(idx, bool) or not isinstance(idx, int) or not 0 <= idx < expected:
            raise BadResponse("rerank: bad id")
        if idx in scores:
            raise BadResponse("rerank: duplicate id")
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            raise BadResponse("rerank: bad score")
        # Range first: it rejects NaN and huge ints without converting them to float.
        if not 0.0 <= score <= 1.0 or not math.isfinite(score):
            raise BadResponse("rerank: score out of range")
        scores[idx] = float(score)
    if len(scores) != expected:
        raise BadResponse("rerank: missing ids")
    return [scores[i] for i in range(expected)]


_WORD = re.compile(r"\w+")
_STOPWORDS = frozenset(
    {"a", "an", "the", "of", "to", "is", "and", "in", "on", "for", "my", "s", "i", "do", "what"}
)


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOPWORDS}


class FakeReranker:
    """Deterministic and offline: the share of the query's content words found in the text."""

    provider = "fake"
    model = "fake-rerank"

    async def rerank(self, query: str, texts: list[str]) -> list[float]:
        q = _words(query)
        if not q:
            return [0.0] * len(texts)
        return [len(q & _words(t)) / len(q) for t in texts]


class StaticReranker:
    """Scores recorded once from the real model (``just eval-rerank``); the ambient eval only."""

    provider = "static"
    model = "static-rerank"

    def __init__(self, table: dict[str, float]) -> None:
        self._table = table

    @staticmethod
    def key(query: str, text: str) -> str:
        return hashlib.sha256(f"{query}\x00{text}".encode()).hexdigest()

    async def rerank(self, query: str, texts: list[str]) -> list[float]:
        out: list[float] = []
        for t in texts:
            k = self.key(query, t)
            if k not in self._table:
                raise KeyError(f"no recorded rerank score for {k[:12]}: run `just eval-rerank`")
            out.append(self._table[k])
        return out
