"""Gateway contract shared by the gateway, quota, graphs and evals (spec: "Interfaces").

Extend only additively: other tickets code against these names.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol, TypedDict

from pydantic import BaseModel

from budbyte_api.queue import Lane

Task = Literal["route", "extract", "agent", "judge"]
Tier = Literal["full", "small", "no_llm", "queued"]
Role = Literal["system", "user", "assistant"]


class ChatMessage(TypedDict):
    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class LLMRequest:
    task: Task
    messages: list[ChatMessage]
    user_id: str | None = None
    lane: Lane = Lane.INTERACTIVE
    response_model: type[BaseModel] | None = None
    temperature: float = 0.3
    max_tokens: int = 800
    prompt_version: str | None = None
    trace_name: str | None = None
    fresh: bool = False  # ask a model even when the response cache holds an answer


@dataclass(frozen=True, slots=True)
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0


@dataclass(frozen=True, slots=True)
class LLMResult:
    text: str
    parsed: BaseModel | None
    provider: str
    model: str
    tier: Tier
    usage: Usage
    latency_ms: int
    cached: bool = False


@dataclass(frozen=True, slots=True)
class TextDelta:
    text: str


@dataclass(frozen=True, slots=True)
class StreamDone:
    result: LLMResult


StreamEvent = TextDelta | StreamDone


@dataclass(frozen=True, slots=True)
class Attempt:
    provider: str
    model: str
    reason: str  # e.g. "429", "500", "timeout", "invalid_json", "cooldown", "no_key"


class AllProvidersFailed(Exception):  # noqa: N818 - name is part of the spec contract
    def __init__(self, attempts: list[Attempt]) -> None:
        self.attempts = attempts
        summary = ", ".join(f"{a.provider}/{a.model}:{a.reason}" for a in attempts) or "empty chain"
        super().__init__(f"all providers failed ({summary})")


class QuotaExhausted(Exception):  # noqa: N818 - name is part of the spec contract
    def __init__(self, tier: Tier, retry_at: datetime | None = None) -> None:
        self.tier = tier
        self.retry_at = retry_at
        super().__init__(f"quota exhausted (tier={tier})")


class ImageRefused(Exception):  # noqa: N818 - a refusal, like the others here
    """Images never go to an AI provider (owner's rule). Text only."""


class EmbeddingUnavailable(Exception):  # noqa: N818 - name is part of the spec contract
    """Embeddings failed or are not configured. Memory degrades to keyword-only search."""


class RerankUnavailable(Exception):  # noqa: N818 - mirrors EmbeddingUnavailable
    """The reranker failed or is not configured. Ambient recall then shows no memories."""


@dataclass(frozen=True, slots=True)
class EmbedResult:
    vectors: list[list[float]]
    model: str
    provider: str


class LLMGateway(Protocol):
    async def complete(self, req: LLMRequest) -> LLMResult: ...

    def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]: ...

    async def validate_key(self, provider: str, api_key: str) -> bool: ...

    async def embed(self, texts: list[str], *, user_id: str | None, lane: Lane) -> EmbedResult: ...

    async def rerank(self, query: str, texts: list[str], *, user_id: str | None) -> list[float]: ...


# --- Seams: ticket 04 ships the no-op defaults below, ticket 07 the Redis/DB versions. ---


@dataclass(frozen=True, slots=True)
class QuotaDecision:
    tier: Tier
    retry_at: datetime | None = None


class QuotaGuard(Protocol):
    async def decide(self, *, user_id: str | None, lane: Lane, task: Task) -> QuotaDecision: ...

    async def record(
        self, *, user_id: str | None, provider: str, model: str, usage: Usage, byok: bool
    ) -> None: ...


class KeyResolver(Protocol):
    async def user_keys(self, user_id: str) -> dict[str, str]: ...


class ResponseCache(Protocol):
    async def get(self, req: LLMRequest) -> LLMResult | None: ...

    async def put(self, req: LLMRequest, result: LLMResult) -> None: ...


@dataclass(slots=True)
class UnlimitedQuota:
    """Default QuotaGuard: always the full chain, records nothing."""

    tier: Tier = "full"
    recorded: list[tuple[str | None, str, str, Usage]] = field(default_factory=lambda: [])

    async def decide(self, *, user_id: str | None, lane: Lane, task: Task) -> QuotaDecision:
        return QuotaDecision(tier=self.tier)

    async def record(
        self, *, user_id: str | None, provider: str, model: str, usage: Usage, byok: bool
    ) -> None:
        self.recorded.append((user_id, provider, model, usage))


class NoKeys:
    """Default KeyResolver: no BYOK keys."""

    async def user_keys(self, user_id: str) -> dict[str, str]:
        return {}


class NoCache:
    """Default ResponseCache: never hits."""

    async def get(self, req: LLMRequest) -> LLMResult | None:
        return None

    async def put(self, req: LLMRequest, result: LLMResult) -> None:
        return None
