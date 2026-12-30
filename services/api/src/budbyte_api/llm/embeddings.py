"""Embedders (ADR 0007): Cloudflare Workers AI bge-small in production, offline ones elsewhere.

There is no fastembed and no fallback model: vectors from different models can not be compared,
so one model serves every call and a failure surfaces as ``EmbeddingUnavailable`` (memory then
degrades to keyword-only search). Texts and vectors are never logged.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Any, Protocol

import httpx

from budbyte_api.llm.providers import BadResponse, map_transport_errors, raise_for_status

MAX_INPUT_CHARS = 2000  # bge-small caps at 512 tokens; this keeps a request cheap and safe
EMBED_TIMEOUT_SECONDS = 10.0
REPLY_EMBED_TIMEOUT_SECONDS = 3.0  # someone is waiting: better keyword search than a slow reply
_CF_RUN = "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"


class Embedder(Protocol):
    provider: str
    model: str
    dims: int

    async def embed(
        self, texts: list[str], *, seconds: float = EMBED_TIMEOUT_SECONDS
    ) -> list[list[float]]: ...


class CloudflareEmbedder:
    """Native ``/ai/run/{model}`` endpoint (the OpenAI-compatible one has no embeddings here)."""

    def __init__(
        self, http: httpx.AsyncClient, account_id: str, token: str, model: str, dims: int = 384
    ) -> None:
        self._http = http
        self._url = _CF_RUN.format(account_id=account_id, model=model)
        self._token = token
        self.provider = "cloudflare"
        self.model = model
        self.dims = dims

    async def embed(
        self, texts: list[str], *, seconds: float = EMBED_TIMEOUT_SECONDS
    ) -> list[list[float]]:
        with map_transport_errors():
            response = await self._http.post(
                self._url,
                headers={"Authorization": f"Bearer {self._token}"},
                json={"text": [t[:MAX_INPUT_CHARS] for t in texts]},
                timeout=seconds,
            )
        raise_for_status(response)
        try:
            payload: Any = response.json()
        except ValueError as exc:
            raise BadResponse("embeddings: not json") from exc
        return self._vectors(payload, expected=len(texts))

    def _vectors(self, payload: Any, *, expected: int) -> list[list[float]]:
        try:
            ok = payload["success"] is True
            result = payload["result"]
            shape, data = result["shape"], result["data"]
        except (KeyError, TypeError) as exc:
            raise BadResponse("embeddings: unexpected body") from exc
        if not ok or shape != [expected, self.dims]:
            raise BadResponse("embeddings: unexpected shape")
        if not isinstance(data, list) or len(data) != expected:  # pyright: ignore[reportUnknownArgumentType]
            raise BadResponse("embeddings: wrong vector count")
        return [self._checked(v) for v in data]  # pyright: ignore[reportUnknownVariableType]

    def _checked(self, vector: Any) -> list[float]:
        if not isinstance(vector, list) or len(vector) != self.dims:  # pyright: ignore[reportUnknownArgumentType]
            raise BadResponse("embeddings: wrong vector length")
        out: list[float] = []
        for x in vector:  # pyright: ignore[reportUnknownVariableType]
            if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
                raise BadResponse("embeddings: non-finite value")
            out.append(float(x))
        return out


_WORD = re.compile(r"\w+")
_STOPWORDS = frozenset({"a", "an", "the", "of", "to", "is", "and", "in", "on", "for", "my", "s"})


class FakeEmbedder:
    """Deterministic, offline bag of words + character trigrams hashed into ``dims`` buckets.

    Shared words (and word fragments: "birthday" vs "birthdays") give high cosine, unrelated
    text near zero, which is enough to exercise ranking in tests without a model.
    """

    provider = "fake"
    model = "fake-hash-v1"

    def __init__(self, dims: int = 384) -> None:
        self.dims = dims

    async def embed(
        self, texts: list[str], *, seconds: float = EMBED_TIMEOUT_SECONDS
    ) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def _one(self, text: str) -> list[float]:
        tokens = [t for t in _WORD.findall(text.lower()) if t not in _STOPWORDS]
        features = list(tokens)
        for token in tokens:
            padded = f"^{token}$"
            features.extend(padded[i : i + 3] for i in range(len(padded) - 2))
        vec = [0.0] * self.dims
        for feature in features or ["\x00empty"]:  # never a zero vector: pgvector cosine is NaN
            h = int.from_bytes(hashlib.blake2b(feature.encode(), digest_size=8).digest(), "big")
            vec[h % self.dims] += 1.0 if (h >> 63) & 1 else -1.0
        norm = math.sqrt(sum(x * x for x in vec))
        if norm == 0:  # features cancelled exactly: fall back to one fixed axis
            vec[0], norm = 1.0, 1.0
        return [x / norm for x in vec]


class StaticEmbedder:
    """Precomputed vectors keyed by ``sha256(text)``: the recall eval's exact production model."""

    provider = "static"
    model = "static"

    def __init__(self, table: dict[str, list[float]]) -> None:
        self._table = table
        self.dims = len(next(iter(table.values()))) if table else 0

    @staticmethod
    def key(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()

    async def embed(
        self, texts: list[str], *, seconds: float = EMBED_TIMEOUT_SECONDS
    ) -> list[list[float]]:
        out: list[list[float]] = []
        for text in texts:
            try:
                out.append(self._table[self.key(text)])
            except KeyError:
                raise KeyError(
                    "no precomputed embedding for this text; run `just eval-embed` to refresh"
                ) from None
        return out
