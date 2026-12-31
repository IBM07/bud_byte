"""The connection to a PC: who gets in, what goes out, and what comes back once."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any, cast
from uuid import uuid4

import fakeredis
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import WebSocket
from redis.asyncio.client import PubSub
from redis.exceptions import ConnectionError as RedisConnectionError

from budbyte_api.desktop import hub, presence
from budbyte_api.desktop.hub import Hub
from budbyte_api.models import DesktopAction, Device
from budbyte_api.redis_keys import RedisKeys
from budbyte_protocol.actions import Action, FindFile, Lock
from budbyte_protocol.messages import (
    MAX_MESSAGE_BYTES,
    PROTOCOL_VERSION,
    Catalog,
    Challenge,
    Hello,
    OrderMessage,
    Paused,
    Progress,
    Proof,
    Result,
    parse_from_server,
)
from budbyte_protocol.signing import challenge_text, open_order, public_key_to_text, sign_text
from tests.desktop_fakes import NOW, FakeStore

ME = uuid4()
SERVER = Ed25519PrivateKey.generate()
PC = Ed25519PrivateKey.generate()
WAIT = 2.0


class Socket:
    """The PC's end of a WebSocket."""

    def __init__(self) -> None:
        self.to_server: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.to_pc: asyncio.Queue[str] = asyncio.Queue()
        self.closed: asyncio.Future[int] = asyncio.get_running_loop().create_future()

    async def accept(self) -> None: ...

    async def receive(self) -> dict[str, Any]:
        return await self.to_server.get()

    async def send_text(self, text: str) -> None:
        self.to_pc.put_nowait(text)

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        if not self.closed.done():
            self.closed.set_result(code)

    def say(self, message: Any) -> None:
        text = message if isinstance(message, str) else message.model_dump_json()
        self.to_server.put_nowait({"type": "websocket.receive", "text": text})

    async def hear(self) -> Any:
        return parse_from_server(await asyncio.wait_for(self.to_pc.get(), WAIT))

    def hang_up(self) -> None:
        self.to_server.put_nowait({"type": "websocket.disconnect", "code": 1006})

    async def code(self) -> int:
        return await asyncio.wait_for(asyncio.shield(self.closed), WAIT)


class World:
    def __init__(self, fake: FakeStore, redis: Any, keys: RedisKeys) -> None:
        self.store, self.redis, self.keys = fake, redis, keys
        self.time: datetime = NOW
        self.hub = Hub(fake.scope, redis, keys, SERVER, now=lambda: self.time)
        self.pc: Device = fake.pc(ME, public_key=public_key_to_text(PC.public_key()))
        self.tasks: list[asyncio.Task[None]] = []
        self.sockets: list[Socket] = []

    def dial(self) -> Socket:
        socket = Socket()
        self.sockets.append(socket)
        self.tasks.append(asyncio.create_task(self.hub.serve(cast(WebSocket, socket))))
        return socket

    async def greet(self) -> tuple[Socket, str]:
        socket = self.dial()
        socket.say(Hello(protocol=PROTOCOL_VERSION, app_version="1", device_id=self.pc.id))
        challenge = await socket.hear()
        assert isinstance(challenge, Challenge)
        return socket, challenge.nonce

    async def connect(self, *before_catalog: Any) -> Socket:
        socket, nonce = await self.greet()
        socket.say(Proof(signature=sign_text(PC, challenge_text(self.pc.id, nonce))))
        for message in before_catalog:
            socket.say(message)
        socket.say(Catalog(apps=["Spotify"]))
        await until(lambda: presence.online(self.redis, self.keys, [self.pc.id]))
        return socket

    async def approved(self, action: Action | None = None, pc: Device | None = None) -> Any:
        row = await self.store.create(
            None, ME, (pc or self.pc).id, action=action or Lock(), now=self.time,
            summary="Lock Desk PC", detail="d", reason="r", channel="telegram", chat_id=5,
        )  # fmt: skip
        await self.store.move(None, row.id, user_id=ME, to="approved", now=self.time)
        return row

    async def wake(self) -> None:
        await presence.wake(self.redis, self.keys, self.pc.id)

    async def told(self) -> list[dict[str, Any]]:
        raw: list[str] = await self.redis.lrange(self.keys.queue("interactive"), 0, -1)
        return [json.loads(r) for r in raw]


async def until(check: Callable[[], Any | Awaitable[Any]]) -> None:
    async with asyncio.timeout(WAIT):
        while True:
            got = check()
            if await got if asyncio.iscoroutine(got) else got:
                return
            await asyncio.sleep(0)


@pytest.fixture
async def w(
    monkeypatch: pytest.MonkeyPatch, fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys
) -> AsyncIterator[World]:
    fake = FakeStore()
    monkeypatch.setattr(hub, "store", fake)
    monkeypatch.setattr(hub.activity, "add", fake.add_activity)
    world = World(fake, fake_redis, keys)
    world.hub.start()
    yield world
    await asyncio.wait_for(world.hub.stop(), WAIT)
    for socket in world.sockets:
        socket.hang_up()
    await asyncio.wait_for(asyncio.gather(*world.tasks), WAIT)


async def test_a_wrong_proof_is_refused(w: World) -> None:
    socket, nonce = await w.greet()
    stranger = Ed25519PrivateKey.generate()
    socket.say(Proof(signature=sign_text(stranger, challenge_text(w.pc.id, nonce))))
    assert await socket.code() == 4401
    assert await presence.online(w.redis, w.keys, [w.pc.id]) == set()


async def test_an_old_proof_is_worth_nothing(w: World) -> None:
    _, first = await w.greet()
    socket, second = await w.greet()
    assert first != second
    socket.say(Proof(signature=sign_text(PC, challenge_text(w.pc.id, first))))
    assert await socket.code() == 4401


async def test_a_removed_pc_is_told_to_stop(w: World) -> None:
    w.pc.revoked_at = NOW
    socket, nonce = await w.greet()
    socket.say(Proof(signature=sign_text(PC, challenge_text(w.pc.id, nonce))))
    assert await socket.code() == 4403


async def test_another_protocol_version_must_update(w: World) -> None:
    socket = w.dial()
    socket.say(Hello(protocol=PROTOCOL_VERSION + 1, app_version="1", device_id=w.pc.id))
    assert await socket.code() == 4426


@pytest.mark.parametrize("noise", ["not json", "{}", Catalog().model_dump_json()])
async def test_noise_instead_of_a_hello_is_refused(w: World, noise: str) -> None:
    socket = w.dial()
    socket.say(noise)
    assert await socket.code() == 4400


async def test_a_silent_stranger_is_dropped(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hub, "HANDSHAKE_SECONDS", 0.01)
    assert await w.dial().code() == 4408


async def test_our_own_slow_database_is_not_held_against_the_pc(
    w: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hub, "HANDSHAKE_SECONDS", 0.2)
    active = w.store.active_device

    async def asleep(*args: Any) -> Any:  # Neon wakes up
        await asyncio.sleep(0.4)
        return await active(*args)

    monkeypatch.setattr(w.store, "active_device", asleep)
    await w.connect()
    await until(lambda: w.pc.last_seen_at == NOW)


async def test_a_message_too_large_closes_the_line(w: World) -> None:
    socket = await w.connect()
    socket.say("x" * (MAX_MESSAGE_BYTES + 1))
    assert await socket.code() == 1009


async def test_connecting_stores_what_is_allowed_there(w: World) -> None:
    socket = await w.connect()
    assert w.pc.catalog["apps"] == ["Spotify"]
    assert w.pc.last_seen_at == NOW
    socket.say(Catalog(sites=["BudByte"]))
    await until(lambda: w.pc.catalog["sites"] == ["BudByte"])


async def test_a_wake_sends_one_signed_order(w: World) -> None:
    socket = await w.connect()
    row = await w.approved(FindFile(query="März"))
    for _ in range(3):
        await w.wake()
    got = await socket.hear()
    assert isinstance(got, OrderMessage)
    order = open_order(SERVER.public_key(), got.order, device_id=w.pc.id, now=NOW)
    assert (order.id, order.action) == (row.id, FindFile(query="März"))
    assert order.expires_at == NOW + timedelta(seconds=60)
    second = await w.approved()  # its order is the very next message: the first came once
    await w.wake()
    following = await socket.hear()
    assert json.loads(following.order.payload)["id"] == str(second.id)


async def test_an_order_waiting_at_connect_goes_out(w: World) -> None:
    row = await w.approved()
    socket = await w.connect()
    got = await socket.hear()
    assert json.loads(got.order.payload)["id"] == str(row.id)


async def test_marked_sent_before_it_leaves(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    row = await w.approved()
    seen: list[tuple[str, bool]] = []
    send = Socket.send_text

    async def spy(self: Socket, text: str) -> None:
        if '"order"' in text:
            seen.append((row.status, w.store.committed))
        await send(self, text)

    monkeypatch.setattr(Socket, "send_text", spy)
    await (await w.connect()).hear()
    assert seen == [("sent", True)]


async def test_an_order_too_old_is_not_sent(w: World) -> None:
    old = await w.approved()
    w.time = NOW + timedelta(seconds=60)
    fresh = await w.approved()
    got = await (await w.connect()).hear()
    assert json.loads(got.order.payload)["id"] == str(fresh.id)
    assert old.status == "approved"


async def test_a_second_connection_replaces_the_first(w: World) -> None:
    first = await w.connect()
    second = await w.connect()
    assert await first.code() == 4409
    await w.approved()
    await w.wake()
    assert isinstance(await second.hear(), OrderMessage)
    assert await presence.online(w.redis, w.keys, [w.pc.id]) == {w.pc.id}


async def _sent(w: World, socket: Socket, action: Action | None = None) -> DesktopAction:
    row = await w.approved(action)
    await w.wake()
    await socket.hear()
    return row


async def test_a_result_is_told_once(w: World) -> None:
    socket = await w.connect()
    row = await _sent(w, socket)
    socket.say(Progress(order_id=row.id))
    await until(lambda: row.status == "running")
    for _ in range(2):
        socket.say(Result(order_id=row.id, ok=True, code="ok"))
    await until(lambda: row.status == "done")
    socket.say(Catalog(apps=["later"]))  # both results are read once this one is
    await until(lambda: w.pc.catalog["apps"] == ["later"])
    (job,) = await w.told()
    assert (job["type"], job["user_id"], job["action_id"]) == ("desktop.tell", str(ME), str(row.id))
    assert "Lock Desk PC" in job["text"]
    (entry,) = w.store.log
    assert (entry["kind"], entry["outcome"], entry["tier"]) == ("action", "done", 1)


async def test_a_result_survives_a_redis_error(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    socket = await w.connect()
    row = await _sent(w, socket)
    later = hub.tell.later

    async def broken(*_a: Any, **_kw: Any) -> None:
        raise RedisConnectionError("away")

    monkeypatch.setattr(hub.tell, "later", broken)
    socket.say(Result(order_id=row.id, ok=True, code="ok"))
    with pytest.raises(RedisConnectionError):
        await asyncio.wait_for(w.tasks.pop(), WAIT)
    assert row.status == "sent"
    monkeypatch.setattr(hub.tell, "later", later)
    await w.connect(Result(order_id=row.id, ok=True, code="ok"))  # the PC repeats it
    await until(w.told)
    assert row.status == "done"
    assert len(await w.told()) == 1


async def test_news_after_no_answer_makes_a_sound(w: World) -> None:
    row = await w.approved()
    for to in ("sent", "unknown"):
        await w.store.move(None, row.id, user_id=ME, to=to, now=NOW)
    await w.connect(Result(order_id=row.id, ok=True, code="ok"))
    await until(w.told)
    assert [job["fresh"] for job in await w.told()] == [True]


async def test_found_files_reach_the_user_but_not_the_log(w: World) -> None:
    socket = await w.connect()
    row = await _sent(w, socket, FindFile(query="rechnung"))
    data = {"files": [{"name": "Rechnung März.pdf", "folder": "Downloads"}]}
    socket.say(Result(order_id=row.id, ok=True, code="ok", data=data))
    await until(lambda: row.status == "done")
    await until(lambda: bool(w.store.log))
    await until(w.told)
    assert "Rechnung März.pdf" in (await w.told())[0]["text"]
    assert "Rechnung" not in str(w.store.log)


@pytest.mark.parametrize(("code", "status"), [("not_allowed", "failed"), ("unknown", "unknown")])
async def test_a_failure_is_never_called_done(w: World, code: str, status: str) -> None:
    socket = await w.connect()
    row = await _sent(w, socket)
    socket.say(Result(order_id=row.id, ok=False, code=code))
    await until(w.told)
    assert (row.status, row.result_code) == (status, code)
    assert "Done" not in (await w.told())[0]["text"]
    assert w.store.log[0]["outcome"] is None


async def test_a_result_for_another_pcs_order_is_ignored(w: World) -> None:
    laptop = w.store.pc(ME, "Laptop")
    row = await w.approved(pc=laptop)
    await w.store.move(None, row.id, user_id=ME, to="sent", now=NOW)
    socket = await w.connect()
    socket.say(Result(order_id=row.id, ok=True, code="ok"))
    socket.say(Progress(order_id=row.id))
    socket.say(Result(order_id=uuid4(), ok=True, code="ok"))
    socket.say(Catalog(apps=["later"]))
    await until(lambda: w.pc.catalog["apps"] == ["later"])
    assert row.status == "sent"
    assert await w.told() == []


async def test_a_late_result_counts_after_a_new_connection(w: World) -> None:
    socket = await w.connect()
    row = await _sent(w, socket)
    socket.hang_up()  # as when the server is replaced
    await until(lambda: w.tasks[0].done())
    await w.connect(Result(order_id=row.id, ok=True, code="ok"))
    assert row.status == "done"
    assert len(await w.told()) == 1


async def test_pause_goes_both_ways(w: World) -> None:
    socket = await w.connect()
    w.pc.paused = True
    await w.approved()
    await w.wake()
    assert await socket.hear() == Paused(paused=True)
    assert socket.to_pc.empty()  # and no order
    socket.say(Paused(paused=False))
    await until(lambda: w.pc.paused is False)
    assert isinstance(await socket.hear(), OrderMessage)


async def test_removing_the_pc_closes_its_line(w: World) -> None:
    socket = await w.connect()
    w.pc.revoked_at = NOW
    await w.wake()
    assert await socket.code() == 4403


async def test_hanging_up_makes_it_offline(w: World) -> None:
    socket = await w.connect()
    w.time = NOW + timedelta(hours=1)
    socket.hang_up()
    await until(lambda: w.tasks[0].done())
    assert await presence.online(w.redis, w.keys, [w.pc.id]) == set()
    assert w.pc.last_seen_at == w.time


async def test_an_old_line_cannot_mark_a_new_one_offline(w: World) -> None:
    """During a deploy the PC is on the new server while the old one still says goodbye."""
    socket = await w.connect()
    await presence.set_online(w.redis, w.keys, w.pc.id, line="another server")
    socket.hang_up()
    await until(lambda: w.tasks[0].done())
    assert await presence.online(w.redis, w.keys, [w.pc.id]) == {w.pc.id}


async def test_an_idle_subscription_is_quiet(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every ping is a paid command: only the clock may cause one."""
    pings: list[int] = []

    async def ping(*_: Any) -> None:
        pings.append(1)

    monkeypatch.setattr(PubSub, "ping", ping)
    socket = await w.connect()
    await w.approved()
    await w.wake()
    await socket.hear()
    assert pings == []


async def test_stopping_sends_every_pc_away_to_reconnect(w: World) -> None:
    socket = await w.connect()
    await w.hub.stop()
    assert await socket.code() == 1012
