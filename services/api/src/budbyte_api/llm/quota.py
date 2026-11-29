"""Redis quota guard: per-model daily headroom, per-user credits, degradation ladder (spec).

All counters are per UTC day (the day comes from the injected clock). Keys expire after 2 days.
Ladder: ``full`` if credits are left and headroom > 0.25 (> 0.4 on the eval lane); ``small`` if
credits are left and headroom > 0.05; otherwise ``no_llm`` (interactive) or ``queued`` (other
lanes). BYOK users skip the credit cap (the headroom ladder still applies to shared models).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from budbyte_api.llm.chains import ChainConfig
from budbyte_api.llm.types import QuotaDecision, Task, Tier, Usage
from budbyte_api.queue import Lane
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings

FULL_HEADROOM = 0.25
EVAL_FULL_HEADROOM = 0.4
SMALL_HEADROOM = 0.05
CREDIT_SCALE_AT = 0.5
MIN_CREDIT_FRACTION = 0.2
KEY_TTL_SECONDS = 2 * 86400

Providers = Collection[str] | Callable[[], Collection[str]]


@dataclass(frozen=True, slots=True)
class UsageToday:
    tier: Tier
    credits_used: int
    credits_limit: int
    byok: bool


def _day(now: float) -> str:
    return datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%d")


def next_utc_midnight(now: float) -> datetime:
    moment = datetime.fromtimestamp(now, UTC)
    return datetime(moment.year, moment.month, moment.day, tzinfo=UTC) + timedelta(days=1)


class RedisQuotaGuard:
    def __init__(
        self,
        redis: Any,
        keys: RedisKeys,
        chains: ChainConfig,
        settings: Settings,
        *,
        available_providers: Providers,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._redis: Any = redis
        self._keys = keys
        self._chains = chains
        self._settings = settings
        self._available = available_providers
        self._clock = clock

    def _providers(self) -> set[str]:
        raw = self._available() if callable(self._available) else self._available
        return set(raw)

    async def _snapshot(self, user_id: str | None, task: Task) -> tuple[float, int]:
        """(headroom, credits_used) with one MGET."""
        day = _day(self._clock())
        providers = self._providers()
        steps = [s for s in self._chains.chain(task, "full") if s.provider in providers]
        names = [self._keys.model_usage(day, s.provider, s.model) for s in steps]
        credit_key = [self._keys.user_credits(day, user_id)] if user_id else []
        wanted = credit_key + names
        values: list[Any] = await self._redis.mget(wanted) if wanted else []
        credits_used = int(values[0] or 0) if credit_key else 0
        used = values[len(credit_key) :]
        ratios = [
            min(1.0, int(u or 0) / self._chains.daily_limits[s.id])
            for s, u in zip(steps, used, strict=True)
        ]
        return round(1.0 - max(ratios, default=0.0), 6), credits_used

    def _credits_limit(self, headroom: float) -> int:
        scale = min(1.0, max(MIN_CREDIT_FRACTION, headroom / CREDIT_SCALE_AT))
        return int(self._settings.user_daily_credits * scale)

    @staticmethod
    def _tier(headroom: float, credits_left: bool, lane: Lane) -> Tier:
        full_at = EVAL_FULL_HEADROOM if lane is Lane.EVAL else FULL_HEADROOM
        if credits_left and headroom > full_at:
            return "full"
        if credits_left and headroom > SMALL_HEADROOM:
            return "small"
        return "no_llm" if lane is Lane.INTERACTIVE else "queued"

    async def decide(
        self, *, user_id: str | None, lane: Lane, task: Task, byok: bool
    ) -> QuotaDecision:
        if byok and user_id is not None:
            # The user's own key goes first in the chain, so shared scarcity must not degrade
            # them: owner decision 2026-11-29 (BYOK always gets the full tier).
            return QuotaDecision(tier="full")
        headroom, credits_used = await self._snapshot(user_id, task)
        capped = user_id is not None and not byok
        credits_left = not capped or credits_used < self._credits_limit(headroom)
        tier = self._tier(headroom, credits_left, lane)
        retry_at = next_utc_midnight(self._clock()) if tier in ("no_llm", "queued") else None
        return QuotaDecision(tier=tier, retry_at=retry_at)

    async def record(
        self, *, user_id: str | None, provider: str, model: str, usage: Usage, byok: bool
    ) -> None:
        day = _day(self._clock())
        async with self._redis.pipeline(transaction=False) as pipe:
            usage_key = self._keys.model_usage(day, provider, model)
            pipe.incr(usage_key)
            pipe.expire(usage_key, KEY_TTL_SECONDS)
            if user_id is not None and not byok:
                credit_key = self._keys.user_credits(day, user_id)
                pipe.incr(credit_key)
                pipe.expire(credit_key, KEY_TTL_SECONDS)
            await pipe.execute()

    async def today(self, user_id: str, byok: bool) -> UsageToday:
        headroom, credits_used = await self._snapshot(user_id, "agent")
        credits_limit = self._credits_limit(headroom)
        credits_left = byok or credits_used < credits_limit
        tier = self._tier(headroom, credits_left, Lane.INTERACTIVE)
        return UsageToday(
            tier=tier, credits_used=credits_used, credits_limit=credits_limit, byok=byok
        )
