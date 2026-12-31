"""The LLM gateway: quota -> chain -> BYOK-first fallback across free providers (ADR 0002).

Cooldowns live in Redis under ``RedisKeys.cooldown``. The value is the *expiry timestamp* from the
injected clock; the Redis TTL is only garbage collection (it can not follow a fake clock). A key
counts as cooling only while ``float(value) > clock()``, so tests drive expiry deterministically.
Provider-wide cooldowns (revoked/invalid shared key) use the model name ``"*"``.

Logging: provider/model/reason/latency only. Never message bodies, never keys.
"""

from __future__ import annotations

import json
import math
import re
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, cast

import httpx
import structlog
from pydantic import BaseModel, SecretStr

from budbyte_api.llm.chains import ChainConfig, Step, load_chains
from budbyte_api.llm.embeddings import (
    EMBED_TIMEOUT_SECONDS,
    REPLY_EMBED_TIMEOUT_SECONDS,
    CloudflareEmbedder,
    Embedder,
    FakeEmbedder,
)
from budbyte_api.llm.providers import (
    AuthError,
    BadResponse,
    ConnectFailed,
    OpenAICompatClient,
    ProviderError,
    RateLimited,
    Timeout,
    raise_for_status,
)
from budbyte_api.llm.quota import next_utc_midnight
from budbyte_api.llm.rerank import CloudflareReranker, FakeReranker, Reranker
from budbyte_api.llm.tracing import GenerationTrace, Tracer, build_tracer
from budbyte_api.llm.types import (
    AllProvidersFailed,
    Attempt,
    ChatMessage,
    EmbeddingUnavailable,
    EmbedResult,
    ImageRefused,
    KeyResolver,
    LLMRequest,
    LLMResult,
    NoCache,
    NoKeys,
    QuotaExhausted,
    QuotaGuard,
    RerankUnavailable,
    ResponseCache,
    StreamDone,
    StreamEvent,
    TextDelta,
    Tier,
    UnlimitedQuota,
    Usage,
)
from budbyte_api.queue import Lane
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings, secret

log = structlog.get_logger()

DEFAULT_COOLDOWN_SECONDS = 60.0
HANG_COOLDOWN_SECONDS = 30.0  # an embed or rerank call that hung: do not wait for the next one
MAX_COOLDOWN_SECONDS = 3600.0
AUTH_COOLDOWN_SECONDS = 3600.0
ALL_MODELS = "*"

_IMAGE = re.compile(r"data:image/[^,\s]{1,100},[A-Za-z0-9+/=_%-]*", re.IGNORECASE)
_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class _Meter:
    """Daily call counters and the "unavailable" error for one metered model (embed, rerank)."""

    name: str
    global_key: Callable[[str], str]
    user_key: Callable[[str, str], str]
    unavailable: type[Exception]


@dataclass(frozen=True, slots=True)
class _Candidate:
    step: Step
    api_key: str | None
    base_url: str | None
    byok: bool
    tier: Tier


@dataclass(frozen=True, slots=True)
class _Plan:
    tier: Tier
    candidates: list[_Candidate]
    messages: list[ChatMessage]


def _without_images(req: LLMRequest) -> LLMRequest:
    """No image reaches a provider: neither as a message part nor pasted into the text."""
    messages: list[ChatMessage] = []
    for m in req.messages:
        content = cast(object, m["content"])  # callers can still pass a list at run time
        if not isinstance(content, str):
            raise ImageRefused("messages to an AI are text only")
        messages.append(ChatMessage(role=m["role"], content=_IMAGE.sub("[image removed]", content)))
    return replace(req, messages=messages)


def _extract_json(text: str) -> str:
    """Tolerate ```json fences and prose around a single JSON object."""
    fenced = _FENCE.search(text)
    if fenced:
        return fenced.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text.strip()


def _with_schema(messages: list[ChatMessage], model: type[BaseModel]) -> list[ChatMessage]:
    schema = json.dumps(model.model_json_schema())
    instruction = (
        "Reply with ONLY one JSON object (no prose, no code fences) that matches this JSON "
        f"schema:\n{schema}"
    )
    out = [ChatMessage(role=m["role"], content=m["content"]) for m in messages]
    if out and out[0]["role"] == "system":
        out[0] = ChatMessage(role="system", content=f"{out[0]['content']}\n\n{instruction}")
    else:
        out.insert(0, ChatMessage(role="system", content=instruction))
    return out


class Gateway:
    """Implements :class:`~budbyte_api.llm.types.LLMGateway`."""

    def __init__(
        self,
        settings: Settings,
        redis: Any,
        keys: RedisKeys,
        *,
        chains: ChainConfig | None = None,
        http: httpx.AsyncClient | None = None,
        quota: QuotaGuard | None = None,
        key_resolver: KeyResolver | None = None,
        cache: ResponseCache | None = None,
        tracer: Tracer | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._settings = settings
        self._redis: Any = redis
        self._keys = keys
        self._chains = chains or load_chains()
        self._owns_http = http is None
        self._http = http or httpx.AsyncClient()
        self._client = OpenAICompatClient(self._http, settings.llm_timeout_seconds)
        self._quota: QuotaGuard = quota or UnlimitedQuota()
        self._key_resolver: KeyResolver = key_resolver or NoKeys()
        self._cache: ResponseCache = cache or NoCache()
        self._tracer: Tracer = tracer or build_tracer(settings)
        self._clock = clock
        self._embedder = self._build_embedder()
        self._reranker = self._build_reranker()
        self._embed_meter = _Meter(
            "embed", keys.embed_calls, keys.embed_user_calls, EmbeddingUnavailable
        )
        self._rerank_meter = _Meter(
            "rerank", keys.rerank_calls, keys.rerank_user_calls, RerankUnavailable
        )

    def _build_embedder(self) -> Embedder | None:
        cfg = self._chains.embeddings
        if self._settings.embed_provider == "fake":
            return FakeEmbedder(cfg.dims)
        token = secret(self._settings.cloudflare_api_token)
        account = self._settings.cloudflare_account_id
        if not token or not account:
            # Boot still works: memory falls back to keyword-only search (ADR 0007).
            log.warning("memory.embeddings_disabled", reason="missing_cloudflare_credentials")
            return None
        return CloudflareEmbedder(self._http, account, token, cfg.model.model, cfg.dims)

    def _build_reranker(self) -> Reranker | None:
        if self._settings.embed_provider == "fake":
            return FakeReranker()
        token = secret(self._settings.cloudflare_api_token)
        account = self._settings.cloudflare_account_id
        if not token or not account:
            return None  # memory.embeddings_disabled already says why; ambient recall shows nothing
        return CloudflareReranker(self._http, account, token, self._chains.rerank.model.model)

    @property
    def chains(self) -> ChainConfig:
        return self._chains

    @property
    def quota(self) -> QuotaGuard:
        return self._quota

    async def aclose(self) -> None:
        self._tracer.flush()
        if self._owns_http:
            await self._http.aclose()

    # --- public API -------------------------------------------------------------------

    async def complete(self, req: LLMRequest) -> LLMResult:
        req = _without_images(req)
        cached = await self._cache_get(req)
        if cached is not None:
            return cached
        started = self._clock()
        plan = await self._plan(req)
        messages = (
            _with_schema(plan.messages, req.response_model) if req.response_model else plan.messages
        )
        attempts: list[Attempt] = []
        for cand in plan.candidates:
            if await self._skip(cand, attempts):
                continue
            tries = 2 if req.response_model else 1
            for _ in range(tries):
                try:
                    completion = await self._client.chat(
                        base_url=cand.base_url or "",
                        api_key=cand.api_key or "",
                        model=cand.step.model,
                        messages=messages,
                        temperature=req.temperature,
                        max_tokens=req.max_tokens,
                        json_mode=req.response_model is not None,
                    )
                    parsed = self._parse(req, completion.text)
                except ProviderError as exc:
                    await self._note_failure(cand, exc, attempts, req)
                    break
                except ValueError:  # JSON / pydantic validation failure: retry once, then next
                    self._note_attempt(cand, "invalid_json", attempts, req)
                    continue
                result = LLMResult(
                    text=completion.text,
                    parsed=parsed,
                    provider=cand.step.provider,
                    model=cand.step.model,
                    tier=cand.tier,
                    usage=completion.usage,
                    latency_ms=self._elapsed_ms(started),
                    cached=False,
                )
                await self._succeeded(req, cand, result, attempts, plan)
                await self._cache_put(req, result)
                return result
        self._failed(req, plan, attempts, started)
        raise AllProvidersFailed(attempts)

    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        """Stream text deltas. Fallback is allowed only before the first delta was emitted.

        ``response_model`` is ignored here (structured output needs the whole reply: use
        ``complete``).
        """
        req = _without_images(req)
        started = self._clock()
        plan = await self._plan(req)
        attempts: list[Attempt] = []
        for cand in plan.candidates:
            if await self._skip(cand, attempts):
                continue
            parts: list[str] = []
            usage = Usage()
            try:
                async for item in self._client.stream_chat(
                    base_url=cand.base_url or "",
                    api_key=cand.api_key or "",
                    model=cand.step.model,
                    messages=plan.messages,
                    temperature=req.temperature,
                    max_tokens=req.max_tokens,
                ):
                    if isinstance(item, str):
                        parts.append(item)
                        yield TextDelta(item)
                    else:
                        usage = item
                if not parts:
                    raise BadResponse("empty stream", reason="empty_response")
            except ProviderError as exc:
                await self._note_failure(cand, exc, attempts, req)
                if parts:  # the user already saw text: can not switch model mid-reply
                    self._failed(req, plan, attempts, started)
                    raise AllProvidersFailed(attempts) from exc
                continue
            result = LLMResult(
                text="".join(parts),
                parsed=None,
                provider=cand.step.provider,
                model=cand.step.model,
                tier=cand.tier,
                usage=usage,
                latency_ms=self._elapsed_ms(started),
            )
            await self._succeeded(req, cand, result, attempts, plan)
            yield StreamDone(result)
            return
        self._failed(req, plan, attempts, started)
        raise AllProvidersFailed(attempts)

    async def embed(self, texts: list[str], *, user_id: str | None, lane: Lane) -> EmbedResult:
        """Embed ``texts`` with the one configured model. No fallback: any provider failure
        raises ``EmbeddingUnavailable`` (so does one user passing ``per_user_daily_limit``); the
        global daily call limit raises ``QuotaExhausted``. ``user_id`` only drives that per-user
        cap, never the user's LLM credits.
        A reply waits less for the provider than background work does."""
        cfg = self._chains.embeddings
        embedder = self._embedder
        if embedder is None:
            raise EmbeddingUnavailable("embeddings are not configured")
        offline = embedder.provider == "fake"  # no quota, cooldown or usage for the hash embedder
        reply = lane is Lane.INTERACTIVE
        seconds = REPLY_EMBED_TIMEOUT_SECONDS if reply else EMBED_TIMEOUT_SECONDS
        # A reply gives up sooner, so its impatience must not stop background work: a memory
        # saved without a vector misses the look for near copies.
        hang_key = f"{cfg.model.model}:reply" if reply else cfg.model.model
        if reply and not offline and await self._cooling(cfg.model.provider, hang_key):
            raise EmbeddingUnavailable("embed provider is cooling down")
        vectors: list[list[float]] = []
        for start in range(0, len(texts), cfg.max_batch):
            batch = texts[start : start + cfg.max_batch]
            if offline:
                vectors.extend(await embedder.embed(batch))
                continue
            meter = self._embed_meter
            await self._metered_gates(
                meter, cfg.model, user_id, cfg.daily_limit, cfg.per_user_daily_limit
            )
            try:
                vectors.extend(await embedder.embed(batch, seconds=seconds))
            except ProviderError as exc:
                await self._metered_failed(meter, cfg.model, exc, hang_key)
                raise EmbeddingUnavailable(f"embedding failed ({exc.reason})") from exc
            await self._metered_recorded(cfg.model, batch)
        return EmbedResult(vectors=vectors, model=embedder.model, provider=embedder.provider)

    async def rerank(self, query: str, texts: list[str], *, user_id: str | None) -> list[float]:
        """Relevance of each text to ``query`` in [0, 1], in input order (ADR 0008). At most
        ``max_contexts`` texts per call. More texts, any provider failure, a missing reranker or
        the per-user cap raises ``RerankUnavailable``; the global daily limit raises
        ``QuotaExhausted``."""
        cfg = self._chains.rerank
        reranker = self._reranker
        if reranker is None:
            raise RerankUnavailable("reranker is not configured")
        if len(texts) > cfg.max_contexts:
            raise RerankUnavailable(f"rerank takes at most {cfg.max_contexts} texts")
        if not texts:
            return []
        if reranker.provider == "fake":
            return await reranker.rerank(query, texts)
        meter = self._rerank_meter
        await self._metered_gates(
            meter, cfg.model, user_id, cfg.daily_limit, cfg.per_user_daily_limit
        )
        try:
            scores = await reranker.rerank(query, texts)
        except ProviderError as exc:
            await self._metered_failed(meter, cfg.model, exc, cfg.model.model)
            raise RerankUnavailable(f"rerank failed ({exc.reason})") from exc
        await self._metered_recorded(cfg.model, [query, *texts])
        return scores

    async def _metered_gates(
        self, meter: _Meter, step: Step, user_id: str | None, daily_limit: int, user_limit: int
    ) -> None:
        # The daily counters are bumped before the call on purpose: they count provider
        # attempts. The user's own cap goes first so an abuser never spends the shared one.
        # Rejected calls (cooling provider, exhausted global limit) never reach the user's
        # counter: they must not eat the user's own cap.
        # One date for the whole call, so both counters agree when midnight falls in between.
        day = datetime.fromtimestamp(self._clock(), UTC).strftime("%Y-%m-%d")
        await self._metered_precheck(meter, step, daily_limit, day)
        if user_id is not None:
            await self._metered_user_gate(meter, user_id, user_limit, day)
        await self._metered_gate(meter, step, daily_limit, day)

    async def _metered_precheck(
        self, meter: _Meter, step: Step, daily_limit: int, day: str
    ) -> None:
        """Cooldown and a read-only look at the global counter, before the per-user bump."""
        if await self._cooling(step.provider, step.model):
            raise meter.unavailable(f"{meter.name} provider is cooling down")
        try:
            used = int(await self._redis.get(meter.global_key(day)) or 0)
        except Exception:
            return  # fail open, like the counter itself
        if used >= daily_limit:
            raise QuotaExhausted("no_llm", next_utc_midnight(self._clock()))

    async def _metered_user_gate(self, meter: _Meter, user_id: str, limit: int, day: str) -> None:
        key = meter.user_key(day, user_id)
        try:
            used = int(await self._redis.incr(key))
            await self._redis.expire(key, 2 * 86400)
        except Exception:
            log.warning(f"llm_{meter.name}_user_counter_failed")  # fail open, like the global one
            return
        if used > limit:
            # Callers degrade (keyword search / no ambient memories); no QuotaExhausted, which
            # means "no LLM at all".
            log.info(f"llm_{meter.name}_user_capped")
            raise meter.unavailable(f"per-user daily {meter.name} limit reached")

    async def _metered_gate(self, meter: _Meter, step: Step, daily_limit: int, day: str) -> None:
        if await self._cooling(step.provider, step.model):
            raise meter.unavailable(f"{meter.name} provider is cooling down")
        key = meter.global_key(day)
        try:
            used = int(await self._redis.incr(key))
            await self._redis.expire(key, 2 * 86400)
        except Exception:
            log.warning(
                f"llm_{meter.name}_counter_failed"
            )  # fail open: a Redis blip must not stop memory
            return
        if used > daily_limit:
            raise QuotaExhausted("no_llm", next_utc_midnight(self._clock()))

    async def _metered_failed(
        self, meter: _Meter, step: Step, exc: ProviderError, hang_key: str
    ) -> None:
        log.info(
            f"llm_{meter.name}_failed", provider=step.provider, model=step.model, reason=exc.reason
        )
        if isinstance(exc, RateLimited):
            await self._set_cooldown(
                step.provider, step.model, exc.retry_after or DEFAULT_COOLDOWN_SECONDS
            )
        elif isinstance(exc, AuthError):
            await self._set_cooldown(step.provider, ALL_MODELS, AUTH_COOLDOWN_SECONDS)
        elif isinstance(exc, (Timeout, ConnectFailed)):
            await self._set_cooldown(step.provider, hang_key, HANG_COOLDOWN_SECONDS)

    async def _metered_recorded(self, step: Step, texts: list[str]) -> None:
        try:
            await self._quota.record(
                # No user_id: embeddings and reranks have their own global daily limits and must
                # not spend the user's LLM credits (both run on every chat turn).
                user_id=None,
                provider=step.provider,
                model=step.model,
                usage=Usage(prompt_tokens=sum(len(t) // 4 for t in texts)),
                byok=False,
            )
        except Exception:
            log.warning("llm_quota_record_failed")

    async def validate_key(self, provider: str, api_key: str) -> bool:
        """True if a tiny completion succeeds, False if the key is refused, raises a
        ``ProviderError`` on anything else. Listing models is not enough: some providers serve
        that list to anyone."""
        spec = self._chains.providers.get(provider)
        if spec is None:
            raise ValueError(f"unknown provider {provider!r}")
        if not spec.own_keys:
            raise ValueError(f"provider {provider!r} does not take a user's own key")
        base_url = spec.resolve_base_url(self._settings)
        model = self._chains.first_model(provider)
        if base_url is None or model is None:
            raise ValueError(f"provider {provider!r} is not configured on this server")
        response = await self._client.probe(base_url=base_url, api_key=api_key, model=model)
        if response.status_code == 200:
            return True
        if response.status_code in (401, 403):
            return False
        if response.status_code == 400 and "api key" in response.text.lower():
            return False  # Gemini's way of refusing a key
        raise_for_status(response)
        raise BadResponse(f"unexpected status {response.status_code}")

    # --- planning ---------------------------------------------------------------------

    async def _plan(self, req: LLMRequest) -> _Plan:
        user_keys: dict[str, str] = {}
        if req.user_id is not None:
            try:
                user_keys = await self._key_resolver.user_keys(req.user_id)
            except Exception:
                log.warning("llm_key_resolver_failed")
        # The user's own keys come first and are never limited. The shared keys behind them
        # follow the quota ladder like anyone else's.
        own = [
            self._candidate(step, user_keys[step.provider], byok=True, tier="full")
            for step in self._chains.chain(req.task, "full")
            if user_keys.get(step.provider)
        ]
        decision = await self._quota.decide(user_id=req.user_id, lane=req.lane, task=req.task)
        exhausted = decision.tier in ("no_llm", "queued")
        if exhausted and not own:
            raise QuotaExhausted(decision.tier, decision.retry_at)
        shared: list[_Candidate] = []
        if not exhausted:
            size = "small" if decision.tier == "small" else "full"
            for step in self._chains.chain(req.task, size):
                if not self._chains.providers[step.provider].shared:
                    continue  # only for people who bring their own key
                secret: object = getattr(
                    self._settings, self._chains.providers[step.provider].key, None
                )
                value = secret.get_secret_value() if isinstance(secret, SecretStr) else None
                shared.append(self._candidate(step, value or None, byok=False, tier=decision.tier))
        tier: Tier = "full" if own else decision.tier
        return _Plan(tier=tier, candidates=own + shared, messages=req.messages)

    def _candidate(self, step: Step, api_key: str | None, *, byok: bool, tier: Tier) -> _Candidate:
        base_url = self._chains.providers[step.provider].resolve_base_url(self._settings)
        return _Candidate(step, api_key, base_url, byok=byok, tier=tier)

    # --- cooldowns --------------------------------------------------------------------

    async def _cooling(self, provider: str, model: str) -> bool:
        try:
            for name in (model, ALL_MODELS):
                raw = await self._redis.get(self._keys.cooldown(provider, name))
                if raw is not None and float(raw) > self._clock():
                    return True
        except Exception:
            log.warning("llm_cooldown_read_failed")
        return False

    async def _set_cooldown(self, provider: str, model: str, seconds: float) -> None:
        seconds = min(max(seconds, 1.0), MAX_COOLDOWN_SECONDS)
        try:
            await self._redis.set(
                self._keys.cooldown(provider, model),
                str(self._clock() + seconds),
                ex=math.ceil(seconds) + 1,  # GC only; the stored timestamp is authoritative
            )
        except Exception:
            log.warning("llm_cooldown_write_failed")

    # --- bookkeeping ------------------------------------------------------------------

    async def _skip(self, cand: _Candidate, attempts: list[Attempt]) -> bool:
        step = cand.step
        if cand.base_url is None or cand.api_key is None:
            attempts.append(Attempt(step.provider, step.model, "no_key"))
            return True
        if not cand.byok and await self._cooling(step.provider, step.model):
            attempts.append(Attempt(step.provider, step.model, "cooldown"))
            return True
        return False

    def _note_attempt(
        self,
        cand: _Candidate,
        reason: str,
        attempts: list[Attempt],
        req: LLMRequest,
        *,
        limit: str | None = None,
    ) -> None:
        attempts.append(Attempt(cand.step.provider, cand.step.model, reason))
        log.info(
            "llm_attempt_failed",
            provider=cand.step.provider,
            model=cand.step.model,
            reason=reason,
            limit=limit,
            byok=cand.byok,
            task=req.task,
        )

    async def _note_failure(
        self, cand: _Candidate, exc: ProviderError, attempts: list[Attempt], req: LLMRequest
    ) -> None:
        limit = exc.limit if isinstance(exc, RateLimited) else None
        self._note_attempt(cand, exc.reason, attempts, req, limit=limit)
        if cand.byok:  # the user key is theirs: never poison the shared cooldowns
            return
        step = cand.step
        if isinstance(exc, RateLimited):
            await self._set_cooldown(
                step.provider, step.model, exc.retry_after or DEFAULT_COOLDOWN_SECONDS
            )
        elif isinstance(exc, AuthError):
            await self._set_cooldown(step.provider, ALL_MODELS, AUTH_COOLDOWN_SECONDS)

    @staticmethod
    def _parse(req: LLMRequest, text: str) -> BaseModel | None:
        if req.response_model is None:
            return None
        return req.response_model.model_validate_json(_extract_json(text))

    def _elapsed_ms(self, started: float) -> int:
        return max(0, int((self._clock() - started) * 1000))

    async def _succeeded(
        self,
        req: LLMRequest,
        cand: _Candidate,
        result: LLMResult,
        attempts: list[Attempt],
        plan: _Plan,
    ) -> None:
        try:
            await self._quota.record(
                user_id=req.user_id,
                provider=result.provider,
                model=result.model,
                usage=result.usage,
                byok=cand.byok,
            )
        except Exception:
            log.warning("llm_quota_record_failed")
        log.info(
            "llm_call",
            provider=result.provider,
            model=result.model,
            task=req.task,
            tier=result.tier,
            latency_ms=result.latency_ms,
            failed_attempts=len(attempts),
            byok=cand.byok,
        )
        self._safe_trace(
            GenerationTrace(
                task=req.task,
                name=req.trace_name or f"llm.{req.task}",
                ok=True,
                provider=result.provider,
                model=result.model,
                tier=result.tier,
                usage=result.usage,
                latency_ms=result.latency_ms,
                attempts=list(attempts),
                messages=plan.messages,
                output=result.text,
                user_id=req.user_id,
                byok=cand.byok,
            )
        )

    def _failed(
        self, req: LLMRequest, plan: _Plan, attempts: list[Attempt], started: float
    ) -> None:
        latency = self._elapsed_ms(started)
        log.warning(
            "llm_all_providers_failed", task=req.task, attempts=len(attempts), latency_ms=latency
        )
        self._safe_trace(
            GenerationTrace(
                task=req.task,
                name=req.trace_name or f"llm.{req.task}",
                ok=False,
                provider=None,
                model=None,
                tier=plan.tier,
                usage=Usage(),
                latency_ms=latency,
                attempts=list(attempts),
                messages=plan.messages,
                user_id=req.user_id,
            )
        )

    def _safe_trace(self, trace: GenerationTrace) -> None:
        try:
            self._tracer.record(trace)
        except Exception:
            log.warning("llm_trace_failed")

    async def _cache_get(self, req: LLMRequest) -> LLMResult | None:
        try:
            return await self._cache.get(req)
        except Exception:
            log.warning("llm_cache_get_failed")
            return None

    async def _cache_put(self, req: LLMRequest, result: LLMResult) -> None:
        try:
            await self._cache.put(req, result)
        except Exception:
            log.warning("llm_cache_put_failed")
