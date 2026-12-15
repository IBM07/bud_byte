"""memory.ingest handler (spec 4.6) with a fake MemoryService and fakeredis."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import UUID, uuid4

import fakeredis
import pytest

from budbyte_api.llm.types import AllProvidersFailed, QuotaExhausted
from budbyte_api.memory.jobs import handle_ingest
from budbyte_api.memory.service import Saved
from budbyte_api.memory.types import Action, Kind, NewMemory, StoreOutcome
from budbyte_api.queue import Job, Lane
from budbyte_api.redis_keys import RedisKeys

USER = uuid4()


def _saved(
    kind: Kind = "person",
    salience: float = 0.9,
    trust: Literal["trusted", "untrusted"] = "trusted",
    action: Action = "inserted",
) -> Saved:
    item = NewMemory(kind, "Sister is called Mia", salience, trust, "web")
    return Saved(item, StoreOutcome(uuid4(), action))


@dataclass
class FakeMemory:
    result: list[Saved] = field(default_factory=lambda: [_saved()])
    error: Exception | None = None
    backfilled: list[UUID] = field(default_factory=lambda: [])
    calls: list[dict[str, Any]] = field(default_factory=lambda: [])

    async def backfill(self, user_id: UUID, limit: int = 20) -> int:
        self.backfilled.append(user_id)
        return 0

    async def extract_and_store(self, user_id: UUID, text: str, **kw: Any) -> list[Saved]:
        self.calls.append({"user_id": user_id, "text": text, **kw})
        if self.error is not None:
            raise self.error
        return self.result


def _job(**kw: Any) -> Job:
    base: Job = {
        "type": "memory.ingest",
        "user_id": str(USER),
        "message_id": "m1",
        "text": "My sister Mia was born on 3 March",
        "channel": "telegram",
        "trust": "trusted",
        "at": "2026-12-13T09:00:00+00:00",
        "skip_extract": False,
    }
    return {**base, **kw}


async def _proposals(r: fakeredis.FakeAsyncRedis, keys: RedisKeys) -> list[dict[str, Any]]:
    raw: list[str] = await r.lrange(keys.queue(Lane.INGEST.value), 0, -1)  # type: ignore[misc]
    return [json.loads(x) for x in raw]


async def test_stores_with_the_job_fields(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    mem = FakeMemory()
    await handle_ingest(_job(), mem, fake_redis, keys)
    assert mem.backfilled == [USER]
    [call] = mem.calls
    assert call["channel"] == "telegram"
    assert call["message_id"] == "m1"
    assert call["trust"] == "trusted"
    assert call["lane"] is Lane.INGEST


async def test_the_users_time_zone_reaches_extraction_and_old_jobs_default_to_utc(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    mem = FakeMemory()
    await handle_ingest(_job(timezone="Asia/Dubai"), mem, fake_redis, keys)
    await handle_ingest(_job(), mem, fake_redis, keys)  # queued before the field existed
    assert [c["timezone"] for c in mem.calls] == ["Asia/Dubai", "UTC"]


async def test_skip_extract_still_backfills_but_does_not_extract(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    mem = FakeMemory()
    await handle_ingest(_job(skip_extract=True), mem, fake_redis, keys)
    assert mem.backfilled == [USER]
    assert mem.calls == []


async def test_unworthy_text_is_not_extracted(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    mem = FakeMemory()
    await handle_ingest(_job(text="thanks"), mem, fake_redis, keys)
    assert mem.calls == []


async def test_trusted_salient_item_enqueues_one_profile_proposal(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    mem = FakeMemory()
    await handle_ingest(_job(), mem, fake_redis, keys)
    assert await _proposals(fake_redis, keys) == [
        {"type": "profile.propose", "user_id": str(USER), "_lane": "ingest"}
    ]
    assert await fake_redis.ttl(keys.profile_propose_lock(str(USER))) > 0


async def test_the_lock_prevents_a_second_proposal(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    mem = FakeMemory()
    await handle_ingest(_job(), mem, fake_redis, keys)
    await handle_ingest(_job(message_id="m2"), mem, fake_redis, keys)
    assert len(await _proposals(fake_redis, keys)) == 1


@pytest.mark.parametrize(
    "saved",
    [
        _saved(trust="untrusted"),
        _saved(kind="place"),
        _saved(salience=0.3),
        _saved(action="reinforced"),
    ],
)
async def test_no_proposal_for_ineligible_items(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, saved: Saved
) -> None:
    mem = FakeMemory(result=[saved])
    await handle_ingest(_job(), mem, fake_redis, keys)
    assert await _proposals(fake_redis, keys) == []


async def test_untrusted_job_passes_untrusted_through(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    mem = FakeMemory(result=[_saved(trust="untrusted")])
    await handle_ingest(_job(trust="untrusted"), mem, fake_redis, keys)
    assert mem.calls[0]["trust"] == "untrusted"
    assert await _proposals(fake_redis, keys) == []


async def test_a_superseded_item_triggers_a_proposal(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    mem = FakeMemory(result=[_saved(action="superseded")])
    await handle_ingest(_job(), mem, fake_redis, keys)
    assert len(await _proposals(fake_redis, keys)) == 1


@pytest.mark.parametrize("error", [QuotaExhausted("small", None), AllProvidersFailed([])])
async def test_quota_and_provider_errors_return_normally(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, error: Exception
) -> None:
    mem = FakeMemory(error=error)
    await handle_ingest(_job(), mem, fake_redis, keys)
    assert await _proposals(fake_redis, keys) == []


async def test_other_errors_propagate_for_the_worker_retry(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> None:
    with pytest.raises(RuntimeError):
        await handle_ingest(_job(), FakeMemory(error=RuntimeError("db")), fake_redis, keys)


@pytest.mark.parametrize("trust", [None, "", "TRUSTED", "yes", "untrusted"])
async def test_trust_fails_closed(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, trust: str | None
) -> None:
    mem = FakeMemory()
    job = _job()
    if trust is None:
        del job["trust"]
    else:
        job["trust"] = trust
    await handle_ingest(job, mem, fake_redis, keys)
    assert mem.calls[0]["trust"] == "untrusted"
