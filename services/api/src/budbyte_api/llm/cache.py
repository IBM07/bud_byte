"""Redis response cache: deterministic-ish calls only (prompt_version set, temperature <= 0.3)."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict
from typing import Any

from budbyte_api.llm.types import LLMRequest, LLMResult, Usage
from budbyte_api.redis_keys import RedisKeys

MAX_CACHEABLE_TEMPERATURE = 0.3
_WS = re.compile(r"\s+")


def _cacheable(req: LLMRequest) -> bool:
    return req.prompt_version is not None and req.temperature <= MAX_CACHEABLE_TEMPERATURE


def cache_digest(req: LLMRequest) -> str:
    payload = {
        "v": req.prompt_version,
        "task": req.task,
        "model": req.response_model.__qualname__ if req.response_model else None,
        "messages": [[m["role"], _WS.sub(" ", m["content"]).strip()] for m in req.messages],
    }
    return hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()


class RedisResponseCache:
    def __init__(self, redis: Any, keys: RedisKeys, *, ttl: int = 86400) -> None:
        self._redis: Any = redis
        self._keys = keys
        self._ttl = ttl

    async def get(self, req: LLMRequest) -> LLMResult | None:
        if req.fresh or not _cacheable(req):
            return None
        raw = await self._redis.get(self._keys.llm_cache(cache_digest(req)))
        if raw is None:
            return None
        try:
            data = json.loads(raw)
            parsed = None
            if req.response_model is not None:
                parsed = req.response_model.model_validate(data["parsed"])
            return LLMResult(
                text=data["text"],
                parsed=parsed,
                provider=data["provider"],
                model=data["model"],
                tier=data["tier"],
                usage=Usage(**data["usage"]),
                latency_ms=data["latency_ms"],
                cached=True,
            )
        except (ValueError, KeyError, TypeError):
            return None  # corrupt or stale-shaped entry: treat as a miss

    async def put(self, req: LLMRequest, result: LLMResult) -> None:
        # Full tier only: a degraded (small) answer must not be served once capacity is back.
        if not _cacheable(req) or result.tier != "full":
            return
        if req.response_model is not None and result.parsed is None:
            return
        data: dict[str, Any] = {
            "text": result.text,
            "parsed": result.parsed.model_dump(mode="json") if result.parsed else None,
            "provider": result.provider,
            "model": result.model,
            "tier": result.tier,
            "usage": asdict(result.usage),
            "latency_ms": result.latency_ms,
        }
        await self._redis.set(
            self._keys.llm_cache(cache_digest(req)), json.dumps(data), ex=self._ttl
        )
