"""Pairing a PC: one code, one try, and only the PC that asked can collect the answer."""

from __future__ import annotations

from uuid import uuid4

import fakeredis
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from budbyte_api.desktop import pairing
from budbyte_api.redis_keys import RedisKeys
from budbyte_protocol.signing import pair_text, public_key_to_text, sign_text
from tests.conftest import stored_keys

ME, OTHER = uuid4(), uuid4()
PC = Ed25519PrivateKey.generate()
KEY = public_key_to_text(PC.public_key())


async def _start(redis: fakeredis.FakeAsyncRedis, keys: RedisKeys) -> tuple[str, str]:
    return await pairing.start(redis, keys, name="Desk PC", public_key=KEY)


def _proof(code: str, signer: Ed25519PrivateKey = PC) -> str:
    return sign_text(signer, pair_text(code))


async def test_the_raw_code_is_never_stored(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    code, _ = await _start(fake_redis, keys)
    stored = [(k, str(await fake_redis.get(k))) for k in await stored_keys(fake_redis)]
    assert len(stored) == 1
    plain = code.replace("-", "")
    assert not any(c in text for pair in stored for text in pair for c in (code, plain))


async def test_a_code_lives_ten_minutes(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    code, number = await _start(fake_redis, keys)
    (key,) = await stored_keys(fake_redis)
    assert 0 < await fake_redis.ttl(key) <= 600
    await pairing.claim(fake_redis, keys, code, ME)
    assert await fake_redis.ttl(key) > 0  # a step never makes it permanent
    await fake_redis.delete(key)
    assert await pairing.claim(fake_redis, keys, code, ME) is None
    assert await pairing.confirm(fake_redis, keys, code, ME, number) is None
    assert (await pairing.collect(fake_redis, keys, code, _proof(code))).status == "expired"


async def test_a_code_may_be_typed_loosely(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    code, number = await _start(fake_redis, keys)
    for typed in (code.lower(), code.replace("-", " "), f" {code} "):
        claim = await pairing.claim(fake_redis, keys, typed, ME)
        assert claim is not None
        assert claim.name == "Desk PC"
        assert number in claim.options
        assert len(set(claim.options)) == 3


async def test_the_right_number_pairs_once(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    code, number = await _start(fake_redis, keys)
    await pairing.claim(fake_redis, keys, code, ME)
    got = await pairing.confirm(fake_redis, keys, code, ME, number)
    assert got == pairing.Confirmed(name="Desk PC", public_key=KEY)
    assert await pairing.confirm(fake_redis, keys, code, ME, number) is None
    assert await pairing.claim(fake_redis, keys, code, ME) is None


async def test_a_wrong_number_ends_the_request(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    code, number = await _start(fake_redis, keys)
    claim = await pairing.claim(fake_redis, keys, code, ME)
    assert claim is not None
    wrong = next(n for n in claim.options if n != number)
    assert await pairing.confirm(fake_redis, keys, code, ME, wrong) is None
    assert await pairing.confirm(fake_redis, keys, code, ME, number) is None
    assert (await pairing.collect(fake_redis, keys, code, _proof(code))).status == "denied"


async def test_a_code_belongs_to_whoever_typed_it_first(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    code, number = await _start(fake_redis, keys)
    assert await pairing.confirm(fake_redis, keys, code, ME, number) is None  # not typed yet
    assert await pairing.claim(fake_redis, keys, code, ME) is not None
    assert await pairing.claim(fake_redis, keys, code, OTHER) is None
    assert await pairing.confirm(fake_redis, keys, code, OTHER, number) is None
    assert await pairing.claim(fake_redis, keys, code, ME) is not None  # typing it again is fine
    assert await pairing.confirm(fake_redis, keys, code, ME, number) is not None


async def test_only_the_pc_that_started_can_collect(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    code, number = await _start(fake_redis, keys)
    await pairing.claim(fake_redis, keys, code, ME)
    await pairing.confirm(fake_redis, keys, code, ME, number)
    assert (await pairing.collect(fake_redis, keys, code, _proof(code))).status == "pending"
    device = uuid4()
    await pairing.finish(fake_redis, keys, code, device, owner="Sam")
    stranger = _proof(code, Ed25519PrivateKey.generate())
    assert (await pairing.collect(fake_redis, keys, code, stranger)).status == "expired"
    for _ in range(2):  # a lost answer can be asked for again
        got = await pairing.collect(fake_redis, keys, code, _proof(code))
        assert (got.status, got.device_id) == ("done", device)
