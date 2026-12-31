from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import fakeredis
import httpx
import pytest
import respx
import structlog
from pydantic import BaseModel, SecretStr

from budbyte_api.llm.chains import ChainConfig, load_chains
from budbyte_api.llm.gateway import Gateway
from budbyte_api.llm.providers import AuthError, BadResponse, ConnectFailed, ProviderError
from budbyte_api.llm.types import (
    AllProvidersFailed,
    EmbeddingUnavailable,
    ImageRefused,
    LLMRequest,
    LLMResult,
    QuotaDecision,
    QuotaExhausted,
    RerankUnavailable,
    StreamDone,
    StreamEvent,
    TextDelta,
    Usage,
)
from budbyte_api.logging import configure_logging
from budbyte_api.queue import Lane
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings

GROQ = "https://groq.test/v1/chat/completions"
GEMINI = "https://gemini.test/v1/chat/completions"
MISTRAL = "https://mistral.test/v1/chat/completions"
GROQ_KEY = "gsk-SECRET-groq-key"
GEMINI_KEY = "gem-SECRET-gemini-key"
USER_KEY = "user-SECRET-byok-key"
PROMPT_TEXT = "my-private-prompt-text-xyz"

EMBEDDINGS = {
    "model": "cloudflare/@cf/baai/bge-small-en-v1.5",
    "dims": 384,
    "max_batch": 50,
    "daily_limit": 5000,
    "per_user_daily_limit": 500,
}

RERANK = {
    "model": "cloudflare/@cf/baai/bge-reranker-base",
    "max_contexts": 10,
    "daily_limit": 5000,
    "per_user_daily_limit": 500,
}

CHAINS = ChainConfig.model_validate(
    {
        "providers": {
            "groq": {"base_url": "https://groq.test/v1", "key": "groq_api_key", "family": "oss"},
            "gemini": {
                "base_url": "https://gemini.test/v1",
                "key": "gemini_api_key",
                "family": "gemini",
            },
            "mistral": {
                "base_url": "https://mistral.test/v1",
                "key": "mistral_api_key",
                "family": "mistral",
            },
            "cloudflare": {
                "base_url": "https://cf.test/{cloudflare_account_id}/v1",
                "key": "cloudflare_api_token",
                "family": "cf",
                "own_keys": False,
            },
        },
        "chains": {
            "route": {"full": ["groq/m-a", "gemini/m-b"], "small": ["groq/m-small"]},
            "extract": {"full": ["groq/m-a"]},
            "agent": {"full": ["groq/m-a", "groq/m-a2", "mistral/m-c", "gemini/m-b"]},
            "judge": {"full": ["gemini/m-b"]},
        },
        "embeddings": EMBEDDINGS,
        "rerank": RERANK,
        "daily_limits": {
            "groq/m-a": 1,
            "groq/m-a2": 1,
            "groq/m-small": 1,
            "gemini/m-b": 1,
            "mistral/m-c": 1,
        },
    }
)


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


class Answer(BaseModel):
    answer: str


def ok(text: str = "hello", usage: tuple[int, int] = (3, 2)) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": text, "reasoning": "ignored"}}],
            "usage": {"prompt_tokens": usage[0], "completion_tokens": usage[1]},
            "extra_content": {"google": {"thought_signature": "x"}},
        },
    )


def make_settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "environment": "test",
        "database_url": None,
        "redis_url": SecretStr("redis://unused:6379/0"),
        "sentry_dsn": None,
        "run_migrations_on_startup": False,
        "groq_api_key": SecretStr(GROQ_KEY),
        "gemini_api_key": SecretStr(GEMINI_KEY),
    }
    base.update(overrides)
    return Settings(**base)


def req(**kw: Any) -> LLMRequest:
    kw.setdefault("task", "route")
    kw.setdefault("messages", [{"role": "user", "content": PROMPT_TEXT}])
    return LLMRequest(**kw)


class FakeKeys:
    def __init__(self, keys: dict[str, str]) -> None:
        self.keys = keys

    async def user_keys(self, user_id: str) -> dict[str, str]:
        return self.keys


class RecordingQuota:
    def __init__(self, tier: str = "full") -> None:
        self.tier = tier
        self.records: list[tuple[str, str, bool]] = []

    async def decide(self, *, user_id: str | None, lane: Lane, task: str) -> Any:
        return QuotaDecision(tier=self.tier)  # type: ignore[arg-type]

    async def record(
        self, *, user_id: str | None, provider: str, model: str, usage: Usage, byok: bool
    ) -> None:
        self.records.append((provider, model, byok))


class MemoryCache:
    def __init__(self) -> None:
        self.store: dict[int, LLMResult] = {}

    async def get(self, req: LLMRequest) -> LLMResult | None:
        return self.store.get(hash(req.prompt_version))

    async def put(self, req: LLMRequest, result: LLMResult) -> None:
        self.store[hash(req.prompt_version)] = result


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as client:
        yield client


@pytest.fixture
def rkeys() -> RedisKeys:
    return RedisKeys("test:")


def gateway(
    http: httpx.AsyncClient,
    clock: Clock,
    rkeys: RedisKeys,
    redis: fakeredis.FakeAsyncRedis,
    *,
    settings: Settings | None = None,
    chains: ChainConfig = CHAINS,
    **kw: Any,
) -> Gateway:
    return Gateway(
        settings or make_settings(),
        redis,
        rkeys,
        chains=chains,
        http=http,
        clock=clock,
        **kw,
    )


@respx.mock
async def test_happy_path_uses_first_step_with_bearer_auth(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(GROQ).mock(return_value=ok("hi there"))
    quota = RecordingQuota()
    gw = gateway(http, clock, rkeys, fake_redis, quota=quota)
    result = await gw.complete(req())
    assert result.text == "hi there"
    assert (result.provider, result.model, result.tier) == ("groq", "m-a", "full")
    assert result.usage == Usage(3, 2)
    sent = route.calls.last.request
    assert sent.headers["authorization"] == f"Bearer {GROQ_KEY}"
    assert json.loads(sent.content)["model"] == "m-a"
    assert quota.records == [("groq", "m-a", False)]


@respx.mock
async def test_429_sets_cooldown_then_honoured_then_expires(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    groq = respx.post(GROQ).mock(return_value=httpx.Response(429, headers={"retry-after": "30"}))
    gemini = respx.post(GEMINI).mock(return_value=ok("from gemini"))
    gw = gateway(http, clock, rkeys, fake_redis)

    first = await gw.complete(req())
    assert first.provider == "gemini"
    assert groq.call_count == 1
    assert await fake_redis.exists(rkeys.cooldown("groq", "m-a")) == 1

    clock.now += 10  # still cooling: groq is not even tried
    await gw.complete(req())
    assert groq.call_count == 1
    assert gemini.call_count == 2

    clock.now += 25  # past the 30 s Retry-After
    groq.mock(return_value=ok("groq is back"))
    back = await gw.complete(req())
    assert back.provider == "groq"
    assert groq.call_count == 2


@respx.mock
async def test_a_429_whose_body_breaks_off_still_sets_the_cooldown(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    class Broken(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield b"{"
            raise httpx.ReadTimeout("stalled")

    respx.post(GROQ).mock(
        return_value=httpx.Response(429, headers={"retry-after": "30"}, stream=Broken())
    )
    respx.post(GEMINI).mock(return_value=httpx.Response(500))
    gw = gateway(http, clock, rkeys, fake_redis)
    events = gw.stream(req())
    with pytest.raises(AllProvidersFailed):
        await anext(events)
    assert await fake_redis.exists(rkeys.cooldown("groq", "m-a")) == 1


@respx.mock
@pytest.mark.parametrize("streamed", [False, True])
async def test_a_429_logs_which_limit_it_was_and_nothing_else(
    http: httpx.AsyncClient,
    clock: Clock,
    rkeys: RedisKeys,
    fake_redis: fakeredis.FakeAsyncRedis,
    capsys: pytest.CaptureFixture[str],
    streamed: bool,
) -> None:
    configure_logging("DEBUG")
    try:
        text = f"{PROMPT_TEXT}: Rate limit reached on tokens per minute (TPM): Limit 8000"
        respx.post(GROQ).mock(return_value=httpx.Response(429, text=text))
        respx.post(GEMINI).mock(return_value=httpx.Response(500))
        gw = gateway(http, clock, rkeys, fake_redis)

        async def ask() -> None:
            if streamed:
                [e async for e in gw.stream(req())]
            else:
                await gw.complete(req())

        with pytest.raises(AllProvidersFailed):
            await ask()
    finally:
        structlog.reset_defaults()
    out = capsys.readouterr().out
    assert '"limit": "TPM"' in out
    assert PROMPT_TEXT not in out


@respx.mock
async def test_a_provider_we_do_not_share_is_only_used_with_a_users_own_key(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    raw = CHAINS.model_copy(deep=True)
    raw.providers["mistral"] = raw.providers["mistral"].model_copy(update={"shared": False})
    respx.post(GROQ).mock(return_value=httpx.Response(500))
    respx.post(GEMINI).mock(return_value=httpx.Response(500))
    mistral = respx.post(MISTRAL).mock(return_value=ok("mine"))
    settings = make_settings(mistral_api_key=SecretStr("mis-key"))
    gw = Gateway(settings, fake_redis, rkeys, chains=raw, http=http, clock=lambda: clock.now)
    with pytest.raises(AllProvidersFailed):
        await gw.complete(req(task="agent"))
    assert mistral.call_count == 0
    own = Gateway(
        settings,
        fake_redis,
        rkeys,
        chains=raw,
        http=http,
        clock=lambda: clock.now,
        key_resolver=FakeKeys({"mistral": USER_KEY}),
    )
    assert (await own.complete(req(task="agent", user_id="u1"))).text == "mine"


@respx.mock
async def test_429_without_retry_after_defaults_to_60s(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    groq = respx.post(GROQ).mock(return_value=httpx.Response(429))
    respx.post(GEMINI).mock(return_value=ok())
    gw = gateway(http, clock, rkeys, fake_redis)
    await gw.complete(req())
    clock.now += 59
    await gw.complete(req())
    assert groq.call_count == 1
    clock.now += 2
    await gw.complete(req())
    assert groq.call_count == 2


@respx.mock
async def test_5xx_falls_back_without_cooldown(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(GROQ).mock(return_value=httpx.Response(503))
    respx.post(GEMINI).mock(return_value=ok("g"))
    result = await gateway(http, clock, rkeys, fake_redis).complete(req())
    assert result.provider == "gemini"


@respx.mock
@pytest.mark.parametrize("error", [httpx.ReadTimeout("slow"), httpx.ConnectError("down")])
async def test_timeout_and_connect_error_fall_back(
    http: httpx.AsyncClient,
    clock: Clock,
    rkeys: RedisKeys,
    fake_redis: fakeredis.FakeAsyncRedis,
    error: Exception,
) -> None:
    respx.post(GROQ).mock(side_effect=error)
    respx.post(GEMINI).mock(return_value=ok("g"))
    result = await gateway(http, clock, rkeys, fake_redis).complete(req())
    assert result.provider == "gemini"


@respx.mock
async def test_invalid_json_retries_same_step_once_then_next(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    groq = respx.post(GROQ).mock(return_value=ok("not json"))
    respx.post(GEMINI).mock(return_value=ok('{"answer": "42"}'))
    result = await gateway(http, clock, rkeys, fake_redis).complete(req(response_model=Answer))
    assert groq.call_count == 2  # one retry on the same step
    assert result.provider == "gemini"
    assert result.parsed == Answer(answer="42")


@respx.mock
async def test_invalid_json_then_valid_on_retry_stays_on_step(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    groq = respx.post(GROQ).mock(side_effect=[ok('{"wrong": 1}'), ok('{"answer": "ok"}')])
    gemini = respx.post(GEMINI).mock(return_value=ok())
    result = await gateway(http, clock, rkeys, fake_redis).complete(req(response_model=Answer))
    assert result.provider == "groq"
    assert groq.call_count == 2
    assert gemini.call_count == 0


@respx.mock
async def test_structured_output_request_shape_and_fence_tolerance(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(GROQ).mock(return_value=ok('Sure!\n```json\n{"answer": "fenced"}\n```'))
    messages: Any = [
        {"role": "system", "content": "be brief"},
        {"role": "user", "content": "q"},
    ]
    result = await gateway(http, clock, rkeys, fake_redis).complete(
        req(response_model=Answer, messages=messages)
    )
    assert result.parsed == Answer(answer="fenced")
    body = json.loads(route.calls.last.request.content)
    assert body["response_format"] == {"type": "json_object"}
    assert body["messages"][0]["role"] == "system"
    assert body["messages"][0]["content"].startswith("be brief")
    assert "answer" in body["messages"][0]["content"]  # the JSON schema
    assert body["messages"][1] == {"role": "user", "content": "q"}
    assert messages[0]["content"] == "be brief"  # the caller's list is not mutated


@respx.mock
async def test_structured_output_adds_system_message_when_missing(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(GROQ).mock(return_value=ok('{"answer": "x"}'))
    await gateway(http, clock, rkeys, fake_redis).complete(req(response_model=Answer))
    body = json.loads(route.calls.last.request.content)
    assert body["messages"][0]["role"] == "system"
    assert body["messages"][1]["role"] == "user"


@respx.mock
async def test_missing_shared_key_skips_provider(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    groq = respx.post(GROQ).mock(return_value=ok())
    respx.post(GEMINI).mock(return_value=ok("g"))
    gw = gateway(http, clock, rkeys, fake_redis, settings=make_settings(groq_api_key=None))
    result = await gw.complete(req())
    assert result.provider == "gemini"
    assert groq.call_count == 0


@respx.mock
async def test_byok_step_goes_first_and_uses_user_key(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    groq = respx.post(GROQ).mock(return_value=ok("shared"))
    gemini = respx.post(GEMINI).mock(return_value=ok("byok"))
    quota = RecordingQuota()
    gw = gateway(
        http, clock, rkeys, fake_redis, quota=quota, key_resolver=FakeKeys({"gemini": USER_KEY})
    )
    result = await gw.complete(req(user_id="u1"))
    assert result.provider == "gemini"
    assert groq.call_count == 0
    assert gemini.calls.last.request.headers["authorization"] == f"Bearer {USER_KEY}"
    assert quota.records == [("gemini", "m-b", True)]


@respx.mock
async def test_byok_failure_falls_back_to_shared_without_cooldown(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    def by_key(request: httpx.Request) -> httpx.Response:
        if request.headers["authorization"].endswith(USER_KEY):
            return httpx.Response(429)
        return ok("shared gemini")

    respx.post(GEMINI).mock(side_effect=by_key)
    respx.post(GROQ).mock(return_value=httpx.Response(500))
    gw = gateway(http, clock, rkeys, fake_redis, key_resolver=FakeKeys({"gemini": USER_KEY}))
    result = await gw.complete(req(user_id="u1"))
    assert result.text == "shared gemini"
    assert await fake_redis.exists(rkeys.cooldown("gemini", "m-b")) == 0


@respx.mock
async def test_auth_error_on_shared_key_cools_provider_for_an_hour(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    groq = respx.post(GROQ).mock(return_value=httpx.Response(401))
    respx.post(GEMINI).mock(return_value=ok("g"))
    gw = gateway(http, clock, rkeys, fake_redis)
    await gw.complete(req(task="agent"))  # groq/m-a gets 401 -> whole provider cooled
    assert groq.call_count == 1
    clock.now += 3000
    await gw.complete(req(task="agent"))
    assert groq.call_count == 1  # m-a2 skipped via the provider-wide cooldown
    clock.now += 700
    await gw.complete(req(task="agent"))
    assert groq.call_count == 2


@respx.mock
async def test_all_providers_failed_lists_every_attempt(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(GROQ).mock(return_value=httpx.Response(429))
    respx.post(GEMINI).mock(return_value=httpx.Response(502))
    respx.post(MISTRAL).mock(side_effect=httpx.ReadTimeout("t"))
    gw = gateway(
        http,
        clock,
        rkeys,
        fake_redis,
        settings=make_settings(mistral_api_key=SecretStr("mis-key")),
    )
    with pytest.raises(AllProvidersFailed) as info:
        await gw.complete(req(task="agent"))
    got = [(a.provider, a.model, a.reason) for a in info.value.attempts]
    assert got == [
        ("groq", "m-a", "429"),
        ("groq", "m-a2", "429"),
        ("mistral", "m-c", "timeout"),
        ("gemini", "m-b", "502"),
    ]


@respx.mock
async def test_skipped_steps_appear_in_attempts(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(GEMINI).mock(return_value=httpx.Response(500))
    gw = gateway(http, clock, rkeys, fake_redis, settings=make_settings(groq_api_key=None))
    with pytest.raises(AllProvidersFailed) as info:
        await gw.complete(req())
    assert [(a.provider, a.reason) for a in info.value.attempts] == [
        ("groq", "no_key"),
        ("gemini", "500"),
    ]


@respx.mock
async def test_full_groq_outage_falls_back_to_gemini_with_packaged_chains(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    cfg = load_chains()
    groq = respx.post("https://api.groq.com/openai/v1/chat/completions").mock(
        return_value=httpx.Response(503)
    )
    gemini = respx.post(
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    ).mock(return_value=ok("gemini answers"))
    gw = gateway(http, clock, rkeys, fake_redis, chains=cfg)
    result = await gw.complete(req(task="agent"))
    assert result.provider == "gemini"
    assert result.model == "gemini-3.5-flash"
    assert groq.call_count == 2  # gpt-oss-120b and qwen: both Groq models were tried first
    assert gemini.call_count == 1


@respx.mock
async def test_quota_small_tier_uses_small_chain(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(GROQ).mock(return_value=ok())
    gw = gateway(http, clock, rkeys, fake_redis, quota=RecordingQuota("small"))
    result = await gw.complete(req())
    assert (result.model, result.tier) == ("m-small", "small")
    assert json.loads(route.calls.last.request.content)["model"] == "m-small"


@respx.mock
@pytest.mark.parametrize("tier", ["no_llm", "queued"])
async def test_quota_exhausted_raises_without_calling_providers(
    http: httpx.AsyncClient,
    clock: Clock,
    rkeys: RedisKeys,
    fake_redis: fakeredis.FakeAsyncRedis,
    tier: str,
) -> None:
    groq = respx.post(GROQ).mock(return_value=ok())
    gw = gateway(http, clock, rkeys, fake_redis, quota=RecordingQuota(tier))
    with pytest.raises(QuotaExhausted) as info:
        await gw.complete(req())
    assert info.value.tier == tier
    assert groq.call_count == 0


@respx.mock
async def test_cache_hit_skips_providers_and_miss_is_stored(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    groq = respx.post(GROQ).mock(return_value=ok("fresh"))
    cache = MemoryCache()
    gw = gateway(http, clock, rkeys, fake_redis, cache=cache)
    first = await gw.complete(req(prompt_version="v1"))
    assert first.text == "fresh"
    assert cache.store
    cached = LLMResult("cached", None, "x", "y", "full", Usage(), 0, cached=True)
    cache.store[hash("v1")] = cached
    again = await gw.complete(req(prompt_version="v1"))
    assert again.cached
    assert groq.call_count == 1


@respx.mock
async def test_inline_think_block_is_stripped(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(GROQ).mock(return_value=ok("<think>secret reasoning</think>\nFinal answer"))
    result = await gateway(http, clock, rkeys, fake_redis).complete(req())
    assert result.text == "Final answer"


@respx.mock
async def test_empty_content_counts_as_a_failed_attempt(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(GROQ).mock(
        return_value=httpx.Response(200, json={"choices": [{"message": {"content": None}}]})
    )
    respx.post(GEMINI).mock(return_value=ok("g"))
    result = await gateway(http, clock, rkeys, fake_redis).complete(req())
    assert result.provider == "gemini"


# --- streaming ------------------------------------------------------------------------------


def sse(*deltas: str, usage: bool = True) -> bytes:
    lines = [
        "data: " + json.dumps({"choices": [{"delta": {"content": d}}]}) + "\n\n" for d in deltas
    ]
    if usage:
        lines.append(
            "data: "
            + json.dumps({"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 7}})
            + "\n\n"
        )
    lines.append("data: [DONE]\n\n")
    return "".join(lines).encode()


async def collect(gw: Gateway, request: LLMRequest) -> list[StreamEvent]:
    return [event async for event in gw.stream(request)]


@respx.mock
async def test_stream_yields_deltas_then_done(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(GROQ).mock(return_value=httpx.Response(200, content=sse("Hel", "lo")))
    quota = RecordingQuota()
    events = await collect(gateway(http, clock, rkeys, fake_redis, quota=quota), req())
    assert [e.text for e in events if isinstance(e, TextDelta)] == ["Hel", "lo"]
    done = events[-1]
    assert isinstance(done, StreamDone)
    assert done.result.text == "Hello"
    assert done.result.usage == Usage(5, 7)
    assert json.loads(route.calls.last.request.content)["stream"] is True
    assert quota.records == [("groq", "m-a", False)]


@respx.mock
async def test_stream_falls_back_before_first_delta(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(GROQ).mock(return_value=httpx.Response(429, headers={"retry-after": "5"}))
    respx.post(GEMINI).mock(return_value=httpx.Response(200, content=sse("from gemini")))
    events = await collect(gateway(http, clock, rkeys, fake_redis), req())
    assert isinstance(events[0], TextDelta)
    done = events[-1]
    assert isinstance(done, StreamDone)
    assert done.result.provider == "gemini"
    assert await fake_redis.exists(rkeys.cooldown("groq", "m-a")) == 1


class _DiesMidStream(httpx.AsyncByteStream):
    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b'data: {"choices": [{"delta": {"content": "partial"}}]}\n\n'
        raise httpx.ReadError("connection reset")


@respx.mock
async def test_stream_error_after_first_delta_propagates_without_fallback(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(GROQ).mock(return_value=httpx.Response(200, stream=_DiesMidStream()))
    gemini = respx.post(GEMINI).mock(return_value=httpx.Response(200, content=sse("x")))
    gw = gateway(http, clock, rkeys, fake_redis)
    seen: list[StreamEvent] = []

    async def drain() -> None:
        async for event in gw.stream(req()):
            seen.append(event)

    with pytest.raises(AllProvidersFailed) as info:
        await drain()
    assert isinstance(info.value.__cause__, ConnectFailed)
    assert [e.text for e in seen if isinstance(e, TextDelta)] == ["partial"]
    assert gemini.call_count == 0


@respx.mock
async def test_stream_all_failed(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(GROQ).mock(return_value=httpx.Response(500))
    respx.post(GEMINI).mock(side_effect=httpx.ReadTimeout("t"))
    with pytest.raises(AllProvidersFailed) as info:
        await collect(gateway(http, clock, rkeys, fake_redis), req())
    assert [a.reason for a in info.value.attempts] == ["500", "timeout"]


@respx.mock
async def test_stream_strips_think_tags_split_across_chunks(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(GROQ).mock(
        return_value=httpx.Response(
            200, content=sse("<th", "ink>hidden</th", "ink>\n", "Visible", usage=False)
        )
    )
    events = await collect(gateway(http, clock, rkeys, fake_redis), req())
    done = events[-1]
    assert isinstance(done, StreamDone)
    assert done.result.text == "Visible"


# --- validate_key, cloudflare ---------------------------------------------------------------


@respx.mock
async def test_validate_key_makes_a_call_that_needs_the_key(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    """Some providers list models without a key (OpenRouter), so ask for a tiny completion."""
    gw = gateway(http, clock, rkeys, fake_redis)
    chat = respx.post(GROQ)
    chat.mock(return_value=ok(""))
    assert await gw.validate_key("groq", "k1") is True
    sent = chat.calls.last.request
    assert sent.headers["authorization"] == "Bearer k1"
    body = json.loads(sent.content)
    assert (body["model"], body["max_tokens"]) == ("m-a", 1)
    for status in (401, 403):
        chat.mock(return_value=httpx.Response(status))
        assert await gw.validate_key("groq", "bad") is False
    chat.mock(
        return_value=httpx.Response(400, text='[{"error": {"message": "API key not valid."}}]')
    )
    assert await gw.validate_key("groq", "bad") is False  # how Gemini rejects a key
    for status in (400, 429, 500):
        chat.mock(return_value=httpx.Response(status))
        with pytest.raises(ProviderError):
            await gw.validate_key("groq", "k")
    with pytest.raises(ValueError, match="unknown provider"):
        await gw.validate_key("nope", "k")


async def test_cloudflare_cannot_take_a_user_key(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    """Its URL carries the server's account id, so someone else's token could never work."""
    gw = gateway(http, clock, rkeys, fake_redis, chains=load_chains())
    with pytest.raises(ValueError, match="own key"):
        await gw.validate_key("cloudflare", "token")


@respx.mock
async def test_cloudflare_base_url_is_templated_with_account_id(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    cfg = load_chains()
    route = respx.post(
        "https://api.cloudflare.com/client/v4/accounts/acc123/ai/v1/chat/completions"
    )
    route.mock(return_value=ok("cf"))
    settings = make_settings(
        groq_api_key=None,
        gemini_api_key=None,
        cloudflare_account_id="acc123",
        cloudflare_api_token=SecretStr("cf-token"),
    )
    gw = gateway(http, clock, rkeys, fake_redis, settings=settings, chains=cfg)
    result = await gw.complete(req(task="route"))
    assert result.provider == "cloudflare"
    assert route.calls.last.request.headers["authorization"] == "Bearer cf-token"


# --- logging / tracing ----------------------------------------------------------------------


@respx.mock
async def test_secrets_and_prompts_never_appear_in_logs(
    http: httpx.AsyncClient,
    clock: Clock,
    rkeys: RedisKeys,
    fake_redis: fakeredis.FakeAsyncRedis,
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("DEBUG")
    try:
        respx.post(GROQ).mock(return_value=httpx.Response(429, text=f"{GROQ_KEY} {PROMPT_TEXT}"))
        respx.post(GEMINI).mock(return_value=ok(f"reply {PROMPT_TEXT}"))
        gw = gateway(http, clock, rkeys, fake_redis, key_resolver=FakeKeys({"mistral": USER_KEY}))
        await gw.complete(req(user_id="u1"))
        respx.post(GEMINI).mock(return_value=httpx.Response(500))
        with pytest.raises(AllProvidersFailed):
            await gw.complete(req(user_id="u1", task="extract"))
    finally:
        structlog.reset_defaults()
    out = capsys.readouterr().out
    assert "llm_attempt_failed" in out
    for secret in (GROQ_KEY, GEMINI_KEY, USER_KEY, PROMPT_TEXT):
        assert secret not in out


class _BoomTracer:
    def record(self, trace: Any) -> None:
        raise RuntimeError("tracing is down")

    def flush(self) -> None:
        raise RuntimeError("tracing is down")


@respx.mock
async def test_tracer_errors_never_break_a_call(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(GROQ).mock(return_value=ok("fine"))
    gw = gateway(http, clock, rkeys, fake_redis, tracer=_BoomTracer())
    assert (await gw.complete(req())).text == "fine"


def test_error_types_carry_reasons() -> None:
    assert AuthError(401).reason == "401"
    assert BadResponse("x", reason="400").reason == "400"


@respx.mock
async def test_own_key_works_when_the_shared_allowance_is_used_up(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(GEMINI).mock(return_value=ok("mine"))
    gw = gateway(
        http,
        clock,
        rkeys,
        fake_redis,
        quota=RecordingQuota("no_llm"),
        key_resolver=FakeKeys({"gemini": USER_KEY}),
    )
    result = await gw.complete(req(user_id="u1"))
    assert (result.text, result.tier) == ("mine", "full")


@respx.mock
async def test_own_key_failure_cannot_spend_a_used_up_shared_allowance(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    groq = respx.post(GROQ).mock(return_value=ok("shared"))
    gemini = respx.post(GEMINI).mock(return_value=httpx.Response(500))
    gw = gateway(
        http,
        clock,
        rkeys,
        fake_redis,
        quota=RecordingQuota("no_llm"),
        key_resolver=FakeKeys({"gemini": USER_KEY}),
    )
    with pytest.raises(AllProvidersFailed):
        await gw.complete(req(user_id="u1"))
    assert (groq.call_count, gemini.call_count) == (0, 1)


@respx.mock
async def test_own_key_for_another_task_does_not_lift_the_allowance(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    gw = gateway(
        http,
        clock,
        rkeys,
        fake_redis,
        quota=RecordingQuota("no_llm"),
        key_resolver=FakeKeys({"mistral": USER_KEY}),  # not in the route chain
    )
    with pytest.raises(QuotaExhausted):
        await gw.complete(req(user_id="u1"))


@respx.mock
async def test_shared_fallback_after_an_own_key_uses_the_shared_tier(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(GEMINI).mock(return_value=httpx.Response(500))
    groq = respx.post(GROQ).mock(return_value=ok("shared"))
    quota = RecordingQuota("small")
    gw = gateway(
        http, clock, rkeys, fake_redis, quota=quota, key_resolver=FakeKeys({"gemini": USER_KEY})
    )
    result = await gw.complete(req(user_id="u1"))
    assert (result.tier, result.model) == ("small", "m-small")
    assert json.loads(groq.calls.last.request.content)["model"] == "m-small"
    assert quota.records == [("groq", "m-small", False)]


# --- embed ----------------------------------------------------------------------------------

CF_EMBED = "https://api.cloudflare.com/client/v4/accounts/acc1/ai/run/@cf/baai/bge-small-en-v1.5"


def cf_settings(**kw: Any) -> Settings:
    return make_settings(
        cloudflare_account_id="acc1", cloudflare_api_token=SecretStr("cf-SECRET"), **kw
    )


def embed_chains(**overrides: Any) -> ChainConfig:
    return CHAINS.model_copy(update={"embeddings": CHAINS.embeddings.model_copy(update=overrides)})


def cf_reply(request: httpx.Request) -> httpx.Response:
    texts = json.loads(request.content)["text"]
    return httpx.Response(
        200,
        json={
            "success": True,
            "result": {"shape": [len(texts), 384], "data": [[0.5] * 384 for _ in texts]},
        },
    )


@respx.mock
async def test_embed_batches_by_max_batch_and_records_usage(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(CF_EMBED).mock(side_effect=cf_reply)
    quota = RecordingQuota()
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings(), quota=quota)
    result = await gw.embed([f"text {i}" for i in range(120)], user_id="u1", lane=Lane.INGEST)
    assert route.call_count == 3  # 50 + 50 + 20
    calls: list[Any] = list(route.calls)
    assert [len(json.loads(c.request.content)["text"]) for c in calls] == [50, 50, 20]
    assert len(result.vectors) == 120
    assert (result.provider, result.model) == ("cloudflare", "@cf/baai/bge-small-en-v1.5")
    assert quota.records == [("cloudflare", "@cf/baai/bge-small-en-v1.5", False)] * 3
    assert await fake_redis.get(rkeys.embed_calls("1970-01-01")) == "3"


async def test_embed_empty_input_makes_no_call(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings())
    result = await gw.embed([], user_id=None, lane=Lane.INTERACTIVE)
    assert result.vectors == []


@respx.mock
async def test_embed_daily_limit_raises_quota_exhausted(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(CF_EMBED).mock(side_effect=cf_reply)
    gw = gateway(
        http, clock, rkeys, fake_redis, settings=cf_settings(), chains=embed_chains(daily_limit=2)
    )
    await gw.embed(["a"], user_id=None, lane=Lane.INTERACTIVE)
    await gw.embed(["b"], user_id=None, lane=Lane.INTERACTIVE)
    with pytest.raises(QuotaExhausted) as info:
        await gw.embed(["c"], user_id=None, lane=Lane.INTERACTIVE)
    assert info.value.tier == "no_llm"
    assert info.value.retry_at is not None
    assert info.value.retry_at.day == 2  # next UTC midnight
    assert route.call_count == 2  # the third call never reached the provider
    assert await fake_redis.ttl(rkeys.embed_calls("1970-01-01")) > 0


@respx.mock
async def test_embed_per_user_daily_cap_degrades_one_user_without_touching_others(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(CF_EMBED).mock(side_effect=cf_reply)
    gw = gateway(
        http,
        clock,
        rkeys,
        fake_redis,
        settings=cf_settings(),
        chains=embed_chains(per_user_daily_limit=2),
    )
    await gw.embed(["a"], user_id="u1", lane=Lane.INTERACTIVE)
    await gw.embed(["b"], user_id="u1", lane=Lane.INTERACTIVE)
    with pytest.raises(EmbeddingUnavailable):
        await gw.embed(["c"], user_id="u1", lane=Lane.INTERACTIVE)
    assert route.call_count == 2  # the third call never reached the provider
    await gw.embed(["d"], user_id="u2", lane=Lane.INTERACTIVE)  # another user is unaffected
    await gw.embed(["e"], user_id=None, lane=Lane.INTERACTIVE)  # system calls have no user cap
    await gw.embed(["f"], user_id=None, lane=Lane.INTERACTIVE)
    await gw.embed(["g"], user_id=None, lane=Lane.INTERACTIVE)
    assert await fake_redis.ttl(rkeys.embed_user_calls("1970-01-01", "u1")) > 0


@respx.mock
async def test_embed_per_user_counter_resets_on_the_next_utc_day(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(CF_EMBED).mock(side_effect=cf_reply)
    gw = gateway(
        http,
        clock,
        rkeys,
        fake_redis,
        settings=cf_settings(),
        chains=embed_chains(per_user_daily_limit=1),
    )
    await gw.embed(["a"], user_id="u1", lane=Lane.INTERACTIVE)
    with pytest.raises(EmbeddingUnavailable):
        await gw.embed(["b"], user_id="u1", lane=Lane.INTERACTIVE)
    clock.now += 86400
    await gw.embed(["c"], user_id="u1", lane=Lane.INTERACTIVE)


@respx.mock
async def test_embed_429_sets_cooldown_and_next_call_skips_the_provider(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(CF_EMBED).mock(
        return_value=httpx.Response(429, headers={"retry-after": "30"})
    )
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings())
    with pytest.raises(EmbeddingUnavailable):
        await gw.embed(["a"], user_id=None, lane=Lane.INTERACTIVE)
    assert await gw._cooling("cloudflare", "@cf/baai/bge-small-en-v1.5")  # pyright: ignore[reportPrivateUsage]
    with pytest.raises(EmbeddingUnavailable):
        await gw.embed(["a"], user_id=None, lane=Lane.INTERACTIVE)
    assert route.call_count == 1  # cooling: no second request
    clock.now += 31
    route.mock(side_effect=cf_reply)
    assert len((await gw.embed(["a"], user_id=None, lane=Lane.INTERACTIVE)).vectors) == 1


@respx.mock
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(401),
        httpx.Response(
            200, json={"success": True, "result": {"shape": [1, 3], "data": [[1, 2, 3]]}}
        ),
    ],
)
async def test_embed_failures_become_embedding_unavailable(
    http: httpx.AsyncClient,
    clock: Clock,
    rkeys: RedisKeys,
    fake_redis: fakeredis.FakeAsyncRedis,
    response: httpx.Response,
) -> None:
    respx.post(CF_EMBED).mock(return_value=response)
    quota = RecordingQuota()
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings(), quota=quota)
    with pytest.raises(EmbeddingUnavailable):
        await gw.embed(["a"], user_id=None, lane=Lane.INTERACTIVE)
    assert quota.records == []


@respx.mock
async def test_embed_transport_error_becomes_embedding_unavailable(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(CF_EMBED).mock(side_effect=httpx.ConnectError("boom"))
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings())
    with pytest.raises(EmbeddingUnavailable):
        await gw.embed(["a"], user_id=None, lane=Lane.INTERACTIVE)


@respx.mock
@pytest.mark.parametrize("error", [httpx.ReadTimeout("slow"), httpx.ConnectError("boom")])
async def test_a_hanging_embedder_is_skipped_for_half_a_minute(
    http: httpx.AsyncClient,
    clock: Clock,
    rkeys: RedisKeys,
    fake_redis: fakeredis.FakeAsyncRedis,
    error: Exception,
) -> None:
    route = respx.post(CF_EMBED).mock(side_effect=error)
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings())
    for _ in range(3):  # one turn asks more than once: only the first ask may wait
        with pytest.raises(EmbeddingUnavailable):
            await gw.embed(["a"], user_id=None, lane=Lane.INTERACTIVE)
    assert route.call_count == 1
    clock.now += 31
    route.mock(side_effect=cf_reply)
    assert len((await gw.embed(["a"], user_id=None, lane=Lane.INTERACTIVE)).vectors) == 1


@respx.mock
async def test_a_slow_embedding_in_a_reply_does_not_stop_background_work(
    http: httpx.AsyncClient,
    clock: Clock,
    rkeys: RedisKeys,
    fake_redis: fakeredis.FakeAsyncRedis,
) -> None:
    """Saved without a vector, a memory misses the look for near copies."""
    route = respx.post(CF_EMBED).mock(side_effect=httpx.ReadTimeout("slow"))
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings())
    with pytest.raises(EmbeddingUnavailable):
        await gw.embed(["a"], user_id=None, lane=Lane.INTERACTIVE)
    route.mock(side_effect=cf_reply)
    with pytest.raises(EmbeddingUnavailable):
        await gw.embed(["a"], user_id=None, lane=Lane.INTERACTIVE)
    assert len((await gw.embed(["a"], user_id=None, lane=Lane.INGEST)).vectors) == 1


@respx.mock
@pytest.mark.parametrize(("lane", "seconds"), [(Lane.INTERACTIVE, 3.0), (Lane.INGEST, 10.0)])
async def test_a_reply_waits_less_for_embeddings_than_background_work(
    http: httpx.AsyncClient,
    clock: Clock,
    rkeys: RedisKeys,
    fake_redis: fakeredis.FakeAsyncRedis,
    lane: Lane,
    seconds: float,
) -> None:
    route = respx.post(CF_EMBED).mock(side_effect=cf_reply)
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings())
    await gw.embed(["a"], user_id=None, lane=lane)
    assert route.calls.last.request.extensions["timeout"]["read"] == seconds


@respx.mock
async def test_both_daily_counters_use_the_same_day(
    http: httpx.AsyncClient, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    """Midnight falls between two reads of the clock."""

    class Midnight(Clock):
        def __call__(self) -> float:
            self.now += 1
            return self.now

    respx.post(CF_EMBED).mock(side_effect=cf_reply)
    for start in range(86400 - 12, 86400):
        for day in ("1970-01-01", "1970-01-02"):
            await fake_redis.delete(rkeys.embed_calls(day), rkeys.embed_user_calls(day, "u1"))
        clock = Midnight()
        clock.now = float(start)
        gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings())
        await gw.embed(["a"], user_id="u1", lane=Lane.INTERACTIVE)
        days = [
            day
            for day in ("1970-01-01", "1970-01-02")
            for key in (rkeys.embed_calls(day), rkeys.embed_user_calls(day, "u1"))
            if await fake_redis.get(key)
        ]
        assert days[0] == days[1], start


async def test_embed_without_credentials_is_unavailable_and_logs_once(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    with structlog.testing.capture_logs() as logs:
        gw = gateway(http, clock, rkeys, fake_redis)  # no cloudflare credentials
        for _ in range(2):
            with pytest.raises(EmbeddingUnavailable):
                await gw.embed(["a"], user_id=None, lane=Lane.INTERACTIVE)
    assert [e["event"] for e in logs].count("memory.embeddings_disabled") == 1


async def test_embed_fake_provider_is_offline(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    gw = gateway(http, clock, rkeys, fake_redis, settings=make_settings(embed_provider="fake"))
    a = await gw.embed(["Mia birthday"], user_id=None, lane=Lane.INTERACTIVE)
    b = await gw.embed(["Mia birthday"], user_id=None, lane=Lane.INTERACTIVE)
    assert a.vectors == b.vectors
    assert len(a.vectors[0]) == 384
    assert a.provider == "fake"


@respx.mock
async def test_embed_usage_is_recorded_without_the_user(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(CF_EMBED).mock(side_effect=cf_reply)
    seen: list[str | None] = []

    class Spy(RecordingQuota):
        async def record(
            self, *, user_id: str | None, provider: str, model: str, usage: Usage, byok: bool
        ) -> None:
            seen.append(user_id)

    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings(), quota=Spy())
    await gw.embed(["a"], user_id="u1", lane=Lane.INTERACTIVE)
    assert seen == [None]  # embeddings must not spend the user's daily LLM credits


@respx.mock
async def test_embed_calls_rejected_by_cooldown_do_not_count_against_the_user(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(CF_EMBED).mock(return_value=httpx.Response(429, headers={"retry-after": "30"}))
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings())
    with pytest.raises(EmbeddingUnavailable):
        await gw.embed(["a"], user_id="u1", lane=Lane.INTERACTIVE)  # reaches the provider
    for _ in range(3):
        with pytest.raises(EmbeddingUnavailable):
            await gw.embed(["b"], user_id="u1", lane=Lane.INTERACTIVE)  # cooling: rejected
    used = await fake_redis.get(rkeys.embed_user_calls("1970-01-01", "u1"))
    assert used is not None
    assert int(used) == 1


@respx.mock
async def test_embed_calls_rejected_by_the_global_limit_do_not_count_against_the_user(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    respx.post(CF_EMBED).mock(side_effect=cf_reply)
    gw = gateway(
        http, clock, rkeys, fake_redis, settings=cf_settings(), chains=embed_chains(daily_limit=1)
    )
    await gw.embed(["a"], user_id="u2", lane=Lane.INTERACTIVE)  # uses the only global call
    for _ in range(3):
        with pytest.raises(QuotaExhausted):
            await gw.embed(["b"], user_id="u1", lane=Lane.INTERACTIVE)
    assert await fake_redis.get(rkeys.embed_user_calls("1970-01-01", "u1")) is None


# --- rerank ---------------------------------------------------------------------------------

CF_RERANK = "https://api.cloudflare.com/client/v4/accounts/acc1/ai/run/@cf/baai/bge-reranker-base"


def rerank_chains(**overrides: Any) -> ChainConfig:
    return CHAINS.model_copy(update={"rerank": CHAINS.rerank.model_copy(update=overrides)})


def cf_rerank_reply(request: httpx.Request) -> httpx.Response:
    n = len(json.loads(request.content)["contexts"])
    rows = [{"id": i, "score": round(0.9 - 0.1 * i, 2)} for i in range(n)]
    return httpx.Response(200, json={"success": True, "result": {"response": rows[::-1]}})


@respx.mock
async def test_rerank_scores_in_input_order_and_records_usage(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(CF_RERANK).mock(side_effect=cf_rerank_reply)
    quota = RecordingQuota()
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings(), quota=quota)
    assert await gw.rerank("q", ["a", "b", "c"], user_id="u1") == [0.9, 0.8, 0.7]
    assert route.call_count == 1
    assert quota.records == [("cloudflare", "@cf/baai/bge-reranker-base", False)]
    assert await fake_redis.get(rkeys.rerank_calls("1970-01-01")) == "1"
    assert await fake_redis.get(rkeys.rerank_user_calls("1970-01-01", "u1")) == "1"
    assert await fake_redis.get(rkeys.embed_calls("1970-01-01")) is None  # separate counters


async def test_rerank_empty_input_makes_no_call(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings())
    assert await gw.rerank("q", [], user_id=None) == []


async def test_rerank_refuses_more_than_max_contexts(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    gw = gateway(
        http, clock, rkeys, fake_redis, settings=cf_settings(), chains=rerank_chains(max_contexts=2)
    )
    # The callers turn RerankUnavailable into "no ambient memories"; a ValueError ended the turn.
    with pytest.raises(RerankUnavailable, match="at most 2"):
        await gw.rerank("q", ["a", "b", "c"], user_id=None)


@respx.mock
async def test_rerank_daily_limit_raises_quota_exhausted(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(CF_RERANK).mock(side_effect=cf_rerank_reply)
    gw = gateway(
        http, clock, rkeys, fake_redis, settings=cf_settings(), chains=rerank_chains(daily_limit=1)
    )
    await gw.rerank("q", ["a"], user_id=None)
    with pytest.raises(QuotaExhausted):
        await gw.rerank("q", ["a"], user_id=None)
    assert route.call_count == 1


@respx.mock
async def test_rerank_per_user_cap_is_rerank_unavailable(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(CF_RERANK).mock(side_effect=cf_rerank_reply)
    gw = gateway(
        http,
        clock,
        rkeys,
        fake_redis,
        settings=cf_settings(),
        chains=rerank_chains(per_user_daily_limit=1),
    )
    await gw.rerank("q", ["a"], user_id="u1")
    with pytest.raises(RerankUnavailable):
        await gw.rerank("q", ["a"], user_id="u1")
    await gw.rerank("q", ["a"], user_id="u2")
    assert route.call_count == 2


@respx.mock
async def test_a_hanging_reranker_is_skipped_for_half_a_minute(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(CF_RERANK).mock(side_effect=httpx.ReadTimeout("slow"))
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings())
    for _ in range(2):
        with pytest.raises(RerankUnavailable):
            await gw.rerank("q", ["a"], user_id=None)
    assert route.call_count == 1


@respx.mock
async def test_rerank_429_cools_the_reranker_only(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    route = respx.post(CF_RERANK).mock(
        return_value=httpx.Response(429, headers={"retry-after": "30"})
    )
    embed = respx.post(CF_EMBED).mock(side_effect=cf_reply)
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings())
    with pytest.raises(RerankUnavailable):
        await gw.rerank("q", ["a"], user_id=None)
    with pytest.raises(RerankUnavailable):
        await gw.rerank("q", ["a"], user_id=None)
    assert route.call_count == 1  # cooling: no second request
    await gw.embed(["a"], user_id=None, lane=Lane.INTERACTIVE)  # embeddings keep working
    assert embed.call_count == 1


@respx.mock
@pytest.mark.parametrize(
    "response",
    [httpx.Response(500), httpx.Response(401), httpx.Response(200, json={"success": True})],
)
async def test_rerank_failures_become_rerank_unavailable(
    http: httpx.AsyncClient,
    clock: Clock,
    rkeys: RedisKeys,
    fake_redis: fakeredis.FakeAsyncRedis,
    response: httpx.Response,
) -> None:
    respx.post(CF_RERANK).mock(return_value=response)
    quota = RecordingQuota()
    gw = gateway(http, clock, rkeys, fake_redis, settings=cf_settings(), quota=quota)
    with pytest.raises(RerankUnavailable):
        await gw.rerank("q", ["a"], user_id=None)
    assert quota.records == []


async def test_rerank_without_credentials_is_unavailable(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    gw = gateway(http, clock, rkeys, fake_redis)
    with pytest.raises(RerankUnavailable):
        await gw.rerank("q", ["a"], user_id=None)


async def test_rerank_fake_provider_is_offline(
    http: httpx.AsyncClient, clock: Clock, rkeys: RedisKeys, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    gw = gateway(http, clock, rkeys, fake_redis, settings=make_settings(embed_provider="fake"))
    scores = await gw.rerank("jasmine tea", ["Likes jasmine tea", "Sister Mia"], user_id="u1")
    assert scores[0] > scores[1]
    assert await fake_redis.get(rkeys.rerank_calls("1970-01-01")) is None


# --- images never leave (owner's rule, 2026-12-31) ---

PICTURE = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUg=="


async def _use(gw: Gateway, how: str, request: LLMRequest) -> None:
    if how == "complete":
        await gw.complete(request)
    else:
        async for _ in gw.stream(request):
            pass


@pytest.mark.parametrize("how", ["complete", "stream"])
@respx.mock
async def test_a_message_with_an_image_part_is_never_sent(
    how: str,
    http: httpx.AsyncClient,
    clock: Clock,
    rkeys: RedisKeys,
    fake_redis: fakeredis.FakeAsyncRedis,
) -> None:
    calls = [respx.post(url).mock(return_value=ok()) for url in (GROQ, GEMINI, MISTRAL)]
    parts: Any = [
        {"type": "text", "text": "what is this?"},
        {"type": "image_url", "image_url": {"url": PICTURE}},
    ]
    gw = gateway(http, clock, rkeys, fake_redis)
    with pytest.raises(ImageRefused):
        await _use(gw, how, req(messages=[{"role": "user", "content": parts}]))
    assert not any(c.called for c in calls)


@pytest.mark.parametrize("how", ["complete", "stream"])
@respx.mock
async def test_an_image_pasted_as_text_is_taken_out(
    how: str,
    http: httpx.AsyncClient,
    clock: Clock,
    rkeys: RedisKeys,
    fake_redis: fakeredis.FakeAsyncRedis,
) -> None:
    sent = respx.post(GROQ).mock(
        return_value=ok()
        if how == "complete"
        else httpx.Response(
            200, text='data: {"choices":[{"delta":{"content":"hi"}}]}\n\ndata: [DONE]\n\n'
        )
    )
    gw = gateway(http, clock, rkeys, fake_redis)
    text = f"look: {PICTURE} nice?"
    await _use(gw, how, req(messages=[{"role": "user", "content": text}]))
    body = json.loads(sent.calls.last.request.content)
    assert body["messages"][-1]["content"] == "look: [image removed] nice?"
