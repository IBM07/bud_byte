from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from budbyte_api.llm.embeddings import CloudflareEmbedder, FakeEmbedder, StaticEmbedder
from budbyte_api.llm.providers import AuthError, BadResponse, RateLimited, ServerError, Timeout

MODEL = "@cf/baai/bge-small-en-v1.5"
URL = f"https://api.cloudflare.com/client/v4/accounts/acc1/ai/run/{MODEL}"


def vec(seed: float = 0.1, dims: int = 384) -> list[float]:
    return [seed] * dims


def good(n: int = 1, dims: int = 384) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "success": True,
            "result": {"shape": [n, dims], "data": [vec(0.1 * (i + 1), dims) for i in range(n)]},
        },
    )


def embedder(handler: Callable[[httpx.Request], httpx.Response]) -> CloudflareEmbedder:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return CloudflareEmbedder(http, "acc1", "tok-SECRET", MODEL)


def cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


# --- CloudflareEmbedder ---------------------------------------------------------------------


async def test_cloudflare_request_is_exact_and_response_parsed() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return good(2)

    out = await embedder(handler).embed(["hello", "x" * 5000])
    assert len(out) == 2
    assert len(out[0]) == 384
    (request,) = seen
    assert request.method == "POST"
    assert str(request.url) == URL
    assert request.headers["authorization"] == "Bearer tok-SECRET"
    body = json.loads(request.content)
    assert set(body) == {"text"}
    assert body["text"] == ["hello", "x" * 2000]  # truncated to 2000 characters


async def test_cloudflare_exposes_model_and_dims() -> None:
    e = embedder(lambda r: good())
    assert (e.model, e.dims) == (MODEL, 384)


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(429, headers={"retry-after": "7"}), RateLimited),
        (httpx.Response(401), AuthError),
        (httpx.Response(503), ServerError),
        (httpx.Response(400), BadResponse),
    ],
)
async def test_cloudflare_http_errors_are_mapped(
    response: httpx.Response, error: type[Exception]
) -> None:
    with pytest.raises(error):
        await embedder(lambda r: response).embed(["a"])


async def test_cloudflare_retry_after_is_kept() -> None:
    with pytest.raises(RateLimited) as info:
        await embedder(lambda r: httpx.Response(429, headers={"retry-after": "7"})).embed(["a"])
    assert info.value.retry_after == 7


async def test_cloudflare_timeout_is_mapped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    with pytest.raises(Timeout):
        await embedder(handler).embed(["a"])


@pytest.mark.parametrize(
    "payload",
    [
        {"success": True, "result": {"shape": [1, 3], "data": [[0.1, 0.2, 0.3]]}},  # wrong dims
        {"success": True, "result": {"shape": [2, 384], "data": [vec()]}},  # count mismatch
        {"success": True, "result": {"data": [vec()]}},  # no shape
        {"success": False, "result": {"shape": [1, 384], "data": [vec()]}},
        {"success": True, "result": {"shape": [1, 384], "data": ["nope"]}},
        {"success": True, "result": {"shape": [1, 384], "data": [["a"] * 384]}},
        {"success": True, "result": {"shape": [1, 384], "data": [[True] * 384]}},
        {"success": True},
        ["not", "an", "object"],
    ],
)
async def test_cloudflare_bad_shape_is_bad_response(payload: Any) -> None:
    with pytest.raises(BadResponse):
        await embedder(lambda r: httpx.Response(200, json=payload)).embed(["a"])


async def test_cloudflare_nan_and_inf_are_bad_response() -> None:
    for bad in (math.nan, math.inf):
        data = vec()
        data[5] = bad
        body = json.dumps({"success": True, "result": {"shape": [1, 384], "data": [data]}})
        with pytest.raises(BadResponse):  # json.dumps writes NaN / Infinity, as Cloudflare might
            await embedder(lambda r, b=body: httpx.Response(200, content=b)).embed(["a"])


async def test_cloudflare_non_json_is_bad_response() -> None:
    with pytest.raises(BadResponse):
        await embedder(lambda r: httpx.Response(200, content=b"<html>")).embed(["a"])


# --- FakeEmbedder ---------------------------------------------------------------------------


async def test_fake_is_deterministic_and_unit_norm() -> None:
    e = FakeEmbedder()
    (a,) = await e.embed(["sister Mia birthday"])
    (b,) = await FakeEmbedder().embed(["sister Mia birthday"])
    assert a == b
    assert len(a) == 384 == e.dims
    assert math.isclose(math.sqrt(cos(a, a)), 1.0, rel_tol=1e-9)
    assert math.isclose(cos(a, b), 1.0, rel_tol=1e-9)


async def test_fake_shared_words_score_higher() -> None:
    q, near, far = await FakeEmbedder().embed(
        ["sister Mia birthday", "Mia's birthday", "grocery list"]
    )
    assert cos(q, near) > cos(q, far)
    assert cos(q, near) > 0.3


async def test_fake_empty_text_is_still_unit_norm() -> None:
    (v,) = await FakeEmbedder().embed(["   "])
    assert math.isclose(cos(v, v), 1.0, rel_tol=1e-9)


async def test_fake_respects_dims() -> None:
    (v,) = await FakeEmbedder(dims=16).embed(["hi there"])
    assert len(v) == 16


# --- StaticEmbedder -------------------------------------------------------------------------


async def test_static_looks_up_by_sha256_and_names_the_recipe_when_missing() -> None:
    key = hashlib.sha256(b"known").hexdigest()
    e = StaticEmbedder({key: [1.0, 0.0]})
    assert await e.embed(["known"]) == [[1.0, 0.0]]
    assert e.dims == 2
    with pytest.raises(KeyError, match="just eval-embed"):
        await e.embed(["unknown"])
