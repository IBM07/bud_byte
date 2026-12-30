"""Telegram chat path: user creation, typing action, reply (split), dedupe, busy."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import fakeredis
import pytest

from budbyte_api import repo
from budbyte_api.chat.service import TurnBusy
from budbyte_api.chat.telegram_reply import BUSY, FAILED, TEXT_ONLY
from budbyte_api.graphs import TurnDelta, TurnDone, TurnEvent
from budbyte_api.models import User
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.telegram.client import TelegramError
from budbyte_api.telegram.commands import DB_DOWN, CommandContext
from budbyte_api.telegram.text import split_message
from budbyte_api.worker import MAX_ATTEMPTS, handle_job


@dataclass
class Tg:
    sent: list[tuple[int, str]] = field(default_factory=lambda: [])
    actions: list[tuple[int, str]] = field(default_factory=lambda: [])
    order: list[str] = field(default_factory=lambda: [])
    typing_fails: bool = False

    async def send_message(self, chat_id: int, text: str) -> None:
        self.order.append("message")
        self.sent.append((chat_id, text))

    async def send_chat_action(self, chat_id: int, action: str = "typing") -> None:
        if self.typing_fails:
            raise TelegramError("nope")
        self.order.append("typing")
        self.actions.append((chat_id, action))


class Chat:
    def __init__(self) -> None:
        self.zones: list[str] = []
        self.trusts: list[str] = []
        self.message_ids: list[str | None] = []
        self.reply = "hello there"
        self.error: Exception | None = None
        self.calls: list[tuple[str, str, str]] = []

    async def turn(
        self,
        user_id: str,
        channel: str,
        text: str,
        *,
        timezone: str = "UTC",
        trust: str = "trusted",
        message_id: str | None = None,
    ) -> AsyncIterator[TurnEvent]:
        self.message_ids.append(message_id)
        self.trusts.append(trust)
        self.zones.append(timezone)
        self.calls.append((user_id, channel, text))
        if self.error is not None:
            raise self.error
        yield TurnDelta(self.reply[:3])
        yield TurnDone("m1", "full", self.reply)


class _Scope:
    async def __aenter__(self) -> object:
        return object()

    async def __aexit__(self, *_a: object) -> None:
        return None


@dataclass
class Env:
    tg: Tg
    chat: Chat
    ctx: CommandContext
    redis: fakeredis.FakeAsyncRedis
    keys: RedisKeys
    created: list[dict[str, Any]]

    async def run(
        self,
        text: str = "hi",
        *,
        update_id: int | None = 5,
        chat: bool = True,
        forwarded: bool = False,
        attempts: int = 0,
    ) -> None:
        job: dict[str, Any] = {
            "type": "tg.message",
            "chat_id": 42,
            "from_id": 42,
            "username": "ann",
            "first_name": "Ann",
            "text": text,
        }
        if forwarded:
            job["forwarded"] = True
        if attempts:
            job["_attempts"] = attempts
        if update_id is not None:
            job["update_id"] = update_id
        await handle_job(job, ctx=self.ctx, chat=self.chat if chat else None)  # type: ignore[arg-type]


@pytest.fixture
def env(
    settings: Settings,
    fake_redis: fakeredis.FakeAsyncRedis,
    keys: RedisKeys,
    monkeypatch: pytest.MonkeyPatch,
) -> Env:
    created: list[dict[str, Any]] = []
    uid = uuid4()

    async def get_or_create(_db: object, **kw: Any) -> User:
        created.append(kw)
        return User(id=uid, display_name="Ann", timezone="Asia/Dubai", is_admin=kw["is_admin"])

    monkeypatch.setattr(repo, "get_or_create_telegram_user", get_or_create)
    tg = Tg()
    ctx = CommandContext(
        tg=tg,  # type: ignore[arg-type]
        redis=fake_redis,
        keys=keys,
        settings=settings.model_copy(update={"admin_telegram_id": 42}),
        session_scope=lambda: _Scope(),  # type: ignore[arg-type, return-value]
    )
    return Env(tg, Chat(), ctx, fake_redis, keys, created)


async def test_message_creates_user_types_and_replies(env: Env) -> None:
    await env.run("remember milk")
    assert env.created == [{"tg_id": 42, "username": "ann", "first_name": "Ann", "is_admin": True}]
    assert env.tg.actions == [(42, "typing")]
    assert env.tg.order == ["typing", "message"]  # typing comes first
    assert env.tg.sent == [(42, "hello there")]
    assert [c[1:] for c in env.chat.calls] == [("telegram", "remember milk")]
    assert env.chat.zones == ["Asia/Dubai"]


async def test_forwarded_messages_run_the_turn_as_untrusted(env: Env) -> None:
    await env.run("their words", forwarded=True)
    await env.run("my words", update_id=6)
    assert env.chat.trusts == ["untrusted", "trusted"]


async def test_commands_still_win_over_chat(env: Env) -> None:
    await env.run("/start")
    assert "BudByte" in env.tg.sent[-1][1]
    assert env.chat.calls == []


async def test_long_reply_is_split_under_the_limit(env: Env) -> None:
    env.chat.reply = "\n\n".join(f"para {i} " + "x" * 1500 for i in range(5))
    await env.run()
    assert len(env.tg.sent) >= 2
    assert all(len(t) <= 4096 for _, t in env.tg.sent)
    assert "\n\n".join(t for _, t in env.tg.sent) == env.chat.reply


async def test_redelivery_is_deduped_after_the_reply(env: Env) -> None:
    await env.run(update_id=7)
    await env.run(update_id=7)  # at-least-once: the same job again
    assert len(env.chat.calls) == 1
    assert len(env.tg.sent) == 1
    ttl = await env.redis.ttl(env.keys.tg_turn_done(7))
    assert 0 < ttl <= 24 * 3600


async def test_failed_send_is_not_marked_done_so_the_retry_runs(env: Env) -> None:
    async def boom(_c: int, _t: str) -> None:
        raise TelegramError("send failed")

    env.tg.send_message = boom  # type: ignore[method-assign]
    with pytest.raises(TelegramError):
        await env.run(update_id=8)
    assert await env.redis.exists(env.keys.tg_turn_done(8)) == 0


async def test_a_message_sent_during_a_web_reply_is_tried_again_by_itself(env: Env) -> None:
    env.chat.error = TurnBusy()
    for attempts in range(MAX_ATTEMPTS - 1):
        with pytest.raises(TurnBusy):  # the worker puts it back in line
            await env.run(attempts=attempts)
    assert env.tg.sent == []
    env.chat.error = None
    await env.run(attempts=MAX_ATTEMPTS - 1)
    assert env.tg.sent == [(42, "hello there")]


async def test_only_the_last_try_asks_to_send_it_again(env: Env) -> None:
    env.chat.error = TurnBusy()
    await env.run(attempts=MAX_ATTEMPTS - 1)
    assert env.tg.sent == [(42, BUSY)]


async def test_a_job_that_runs_again_keeps_its_message_id(env: Env) -> None:
    env.tg.send_message = _fails  # type: ignore[method-assign]
    for update_id in (7, 8):
        with pytest.raises(TelegramError):
            await env.run(update_id=update_id)
        await env.redis.delete(env.keys.tg_turn_reply(update_id))  # stopped before it was kept
        with pytest.raises(TelegramError):
            await env.run(update_id=update_id)
    first, again, other, _ = env.chat.message_ids
    assert first is not None
    assert first == again != other


async def _fails(_chat_id: int, _text: str) -> None:
    raise TelegramError("send failed")


async def test_unexpected_error_gets_a_friendly_message_without_leaking(env: Env) -> None:
    env.chat.error = RuntimeError("db password is hunter2")
    await env.run()
    assert env.tg.sent == [(42, FAILED)]


async def test_typing_failure_does_not_block_the_reply(env: Env) -> None:
    env.tg.typing_fails = True
    await env.run()
    assert env.tg.sent == [(42, "hello there")]


async def test_non_text_message_gets_a_hint(env: Env) -> None:
    await env.run("")
    assert env.tg.sent == [(42, TEXT_ONLY)]
    assert env.chat.calls == []


async def test_without_chat_service_the_user_is_told(env: Env) -> None:
    await env.run(chat=False)
    assert env.tg.sent == [(42, DB_DOWN)]


def test_split_prefers_paragraph_then_line_then_word_boundaries() -> None:
    assert split_message("short") == ["short"]
    a, b = "a" * 3000, "b" * 3000
    assert split_message(f"{a}\n\n{b}") == [a, b]
    assert split_message(f"{a}\n{b}") == [a, b]
    assert split_message(f"{a} {b}") == [a, b]
    hard = split_message("z" * 9000)
    assert [len(p) for p in hard] == [4096, 4096, 808]


async def test_a_failed_send_is_resent_without_running_the_turn_again(env: Env) -> None:
    env.chat.reply = "a" * 3000 + "\n\n" + "b" * 3000
    real, calls = env.tg.send_message, 0

    async def second_send_fails(chat_id: int, text: str) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise TelegramError("send failed")
        await real(chat_id, text)

    env.tg.send_message = second_send_fails  # type: ignore[method-assign]
    with pytest.raises(TelegramError):
        await env.run(update_id=9)
    await env.run(update_id=9)  # the worker's retry
    assert len(env.chat.calls) == 1
    assert [text[0] for _, text in env.tg.sent] == ["a", "b"]  # nothing sent twice
    assert await env.redis.exists(env.keys.tg_turn_reply(9)) == 0
    assert await env.redis.exists(env.keys.tg_turn_done(9)) == 1


def test_the_busy_reply_asks_for_the_message_again() -> None:
    assert "send that one again" in BUSY
