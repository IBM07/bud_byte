from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from budbyte_api.llm.providers import BadResponse, RateLimited
from budbyte_api.llm.rerank import (
    MAX_CONTEXT_CHARS,
    MAX_QUERY_CHARS,
    CloudflareReranker,
    FakeReranker,
    StaticReranker,
)

MODEL = "@cf/baai/bge-reranker-base"
URL = f"https://api.cloudflare.com/client/v4/accounts/acc1/ai/run/{MODEL}"


def reply(scores: list[tuple[int, Any]]) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "success": True,
            "result": {"response": [{"id": i, "score": s} for i, s in scores]},
            "errors": [],
        },
    )


def reranker(handler: Callable[[httpx.Request], httpx.Response]) -> CloudflareReranker:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return CloudflareReranker(http, "acc1", "tok-SECRET", MODEL)


async def test_request_is_exact_and_scores_come_back_in_input_order() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply([(1, 0.9), (0, 0.1)])  # Cloudflare sorts best first

    out = await reranker(handler).rerank("q" * 5000, ["tea", "x" * 5000])
    assert out == [0.1, 0.9]
    (request,) = seen
    assert str(request.url) == URL
    assert request.headers["authorization"] == "Bearer tok-SECRET"
    body = json.loads(request.content)
    assert set(body) == {"query", "contexts"}
    assert body["query"] == "q" * MAX_QUERY_CHARS
    assert body["contexts"] == [{"text": "tea"}, {"text": "x" * MAX_CONTEXT_CHARS}]


async def test_empty_texts_make_no_call() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no call expected")

    assert await reranker(handler).rerank("q", []) == []


async def test_rate_limit_maps_to_rate_limited() -> None:
    with pytest.raises(RateLimited):
        await reranker(lambda _: httpx.Response(429)).rerank("q", ["a"])


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"success": False, "result": None}),
        httpx.Response(200, json={"success": True, "result": {"response": "nope"}}),
        reply([(0, 0.5)]),  # one id missing
        reply([(0, 0.5), (0, 0.4)]),  # duplicate id, other missing
        reply([(0, 0.5), (5, 0.4)]),  # id out of range
        httpx.Response(
            200,
            content=b'{"success": true, "result": {"response": '
            b'[{"id": 0, "score": NaN}, {"id": 1, "score": 0.2}]}}',
        ),
        reply([(0, 1.5), (1, 0.2)]),  # outside [0, 1]
        reply([(0, 10**400), (1, 0.2)]),  # too big for a float
        reply([(0, True), (1, 0.2)]),
        reply([(0, "0.5"), (1, 0.2)]),
    ],
)
async def test_bad_bodies_are_bad_response(response: httpx.Response) -> None:
    with pytest.raises(BadResponse):
        await reranker(lambda _: response).rerank("q", ["a", "b"])


async def test_fake_reranker_is_deterministic_and_rewards_shared_words() -> None:
    fake = FakeReranker()
    a = await fake.rerank("what tea do I like", ["Likes jasmine tea", "Sister is called Mia"])
    b = await fake.rerank("what tea do I like", ["Likes jasmine tea", "Sister is called Mia"])
    assert a == b
    assert a[0] > a[1]
    assert all(0.0 <= s <= 1.0 for s in a)
    assert (await fake.rerank("hi", ["Likes jasmine tea"]))[0] == 0.0


async def test_static_reranker_reads_its_table_and_names_the_recipe_when_missing() -> None:
    key = hashlib.sha256(b"q\x00tea").hexdigest()
    static = StaticReranker({key: 0.7})
    assert StaticReranker.key("q", "tea") == key
    assert await static.rerank("q", ["tea"]) == [0.7]
    with pytest.raises(KeyError, match="just eval-rerank"):
        await static.rerank("q", ["coffee"])
