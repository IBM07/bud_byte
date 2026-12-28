from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import fakeredis
import httpx
import pytest
from asgi_lifespan import LifespanManager
from pydantic import SecretStr
from redis.exceptions import ConnectionError as RedisConnectionError

from budbyte_api.commitments.types import NudgeEntry
from budbyte_api.main import create_app
from budbyte_api.nudges import index
from budbyte_api.nudges.qstash import verify
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings

CURRENT, NEXT = "sig_current", "sig_next"
HOST, PATH = "api.test", "/internal/tick"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode()


def sign(content: bytes = b"", key: str = CURRENT, alg: str = "HS256", **changes: Any) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": "Upstash",
        "sub": f"https://{HOST}{PATH}",
        "exp": now + 300,
        "nbf": now,
        "iat": now,
        "jti": "jwt_x",
        "body": _b64(hashlib.sha256(content).digest()),
        **changes,
    }
    head = _b64(json.dumps({"alg": alg, "typ": "JWT"}).encode()).rstrip("=")
    payload = _b64(json.dumps(claims).encode()).rstrip("=")
    mac = hmac.new(key.encode(), f"{head}.{payload}".encode(), hashlib.sha256).digest()
    return f"{head}.{payload}.{_b64(mac).rstrip('=')}"


def ok(token: str, body: bytes = b"") -> bool:
    return verify(token, body, keys=[CURRENT, NEXT], host=HOST, path=PATH, now=time.time())


def test_both_keys_are_accepted() -> None:
    assert ok(sign())
    assert ok(sign(key=NEXT))
    assert ok(sign(b'{"a":1}'), b'{"a":1}')


@pytest.mark.parametrize(
    "token",
    [
        "",
        "abc",
        "a.b.c",
        "é.b.c",
        "x" * 5000,
        sign(key="someone-else"),
        sign(alg="none"),
        sign(iss="Evil"),
        sign(sub="https://other.test/internal/tick"),
        sign(sub=f"http://{HOST}{PATH}"),
        sign(sub=f"https://{HOST}/other"),
        sign(exp=int(time.time()) - 60),
        sign(nbf=int(time.time()) + 600),
        sign(exp="soon"),
        sign(body=_b64(hashlib.sha256(b"other").digest())),
        sign(body="%%%"),
        sign().rsplit(".", 1)[0] + ".",
    ],
)
def test_everything_else_is_rejected(token: str) -> None:
    assert not ok(token)


def test_an_empty_key_never_verifies() -> None:
    now = time.time()
    assert not verify(sign(key=""), b"", keys=[""], host=HOST, path=PATH, now=now)
    assert not verify(sign(key=""), b"", keys=[], host=HOST, path=PATH, now=now)


@pytest.fixture
async def api(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis
) -> AsyncIterator[httpx.AsyncClient]:
    on = settings.model_copy(
        update={
            "qstash_current_signing_key": SecretStr(CURRENT),
            "qstash_next_signing_key": SecretStr(NEXT),
        }
    )
    app = create_app(on, redis=fake_redis)
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=f"http://{HOST}") as c:
            yield c


async def test_a_signed_tick_queues_what_is_due_without_a_database(
    api: httpx.AsyncClient, fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    past = datetime.now(UTC) - timedelta(minutes=1)
    await index.sync(fake_redis, keys, uuid4(), [NudgeEntry(uuid4(), past)])
    r = await api.post(PATH, headers={"Upstash-Signature": sign()})
    assert (r.status_code, r.json()) == (200, {"queued": 1})


async def test_unsigned_oversized_and_unconfigured(
    api: httpx.AsyncClient, client: httpx.AsyncClient
) -> None:
    assert (await api.post(PATH)).status_code == 401
    assert (
        await api.post(PATH, headers={"Upstash-Signature": sign()}, content=b"x")
    ).status_code == 401
    assert (await api.post(PATH, content=b"x" * 5000)).status_code == 413
    assert (await client.post(PATH, headers={"Upstash-Signature": sign()})).status_code == 503


async def test_a_redis_outage_answers_503(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def down(*_: Any, **__: Any) -> int:
        raise RedisConnectionError("Connection lost")

    monkeypatch.setattr(index, "dispatch_due", down)
    assert (await api.post(PATH, headers={"Upstash-Signature": sign()})).status_code == 503
