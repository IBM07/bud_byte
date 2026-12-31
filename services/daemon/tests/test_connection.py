"""The line to the server, against a small one on this machine."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from machine import FakeMachine
from websockets.asyncio.server import ServerConnection, serve

from budbyte_daemon.config import Config
from budbyte_daemon.connection import Connection, State, line_url
from budbyte_daemon.journal import Journal
from budbyte_daemon.runner import Runner
from budbyte_protocol.actions import Lock
from budbyte_protocol.messages import (
    Catalog,
    Challenge,
    Hello,
    OrderMessage,
    Paused,
    Progress,
    Proof,
    Result,
    parse_from_device,
)
from budbyte_protocol.signing import Order, challenge_text, proves, sign_order

SERVER = Ed25519PrivateKey.generate()
KEY = Ed25519PrivateKey.generate()
ME = uuid4()
WAIT = 5.0

Session = Callable[["Line"], Any]


class Line:
    def __init__(self, ws: ServerConnection) -> None:
        self.ws = ws

    async def hear(self) -> Any:
        return parse_from_device(await asyncio.wait_for(self.ws.recv(), WAIT))

    async def say(self, message: Any) -> None:
        await self.ws.send(message.model_dump_json())

    async def greet(self, at: datetime | None = None) -> list[Any]:
        """Everything the PC says until it is ready."""
        assert isinstance(await self.hear(), Hello)
        await self.say(Challenge(nonce="n", at=at or datetime.now(UTC)))
        proof = await self.hear()
        assert isinstance(proof, Proof)
        assert proves(KEY.public_key(), challenge_text(ME, "n"), proof.signature)
        said: list[Any] = []
        while not said or not isinstance(said[-1], Catalog):
            said.append(await self.hear())
        return said

    async def order(self) -> Order:
        now = datetime.now(UTC)
        order = Order(
            id=uuid4(), device_id=ME, action=Lock(), issued_at=now,
            expires_at=now + timedelta(seconds=60),
        )  # fmt: skip
        await self.say(OrderMessage(order=sign_order(SERVER, order)))
        return order


class World:
    def __init__(self, folder: Path) -> None:
        self.sessions: list[Session] = []
        self.pauses: list[float] = []
        self.states: list[State] = []
        self.errors: list[BaseException] = []
        self.config = Config()
        self.machine = FakeMachine()
        self.journal = Journal(folder / "j.db", now=lambda: datetime.now(UTC))
        self.runner = Runner(
            ME, SERVER.public_key(), self.journal, self.machine,
            config=lambda: self.config, now=lambda: datetime.now(UTC),
        )  # fmt: skip
        self.url = ""

    async def answer(self, ws: ServerConnection) -> None:
        session = self.sessions.pop(0)
        try:
            await session(Line(ws))
        except BaseException as exc:
            self.errors.append(exc)
            raise

    def _pause(self, paused: bool) -> None:
        self.config = self.config.model_copy(update={"paused": paused})

    async def run(self) -> Connection:
        async def sleep(seconds: float) -> None:
            self.pauses.append(seconds)
            await asyncio.sleep(0)

        connection = Connection(
            self.url, ME, KEY, self.runner, self.journal,
            config=lambda: self.config, on_pause=self._pause, on_state=self.states.append,
            sleep=sleep,
        )  # fmt: skip
        await asyncio.wait_for(connection.run(), WAIT)
        assert self.errors == []
        return connection


async def removed(line: Line) -> None:
    await line.greet()
    await line.ws.close(4403)


@pytest.fixture
async def w(tmp_path: Path) -> AsyncIterator[World]:
    world = World(tmp_path)
    async with serve(world.answer, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        world.url = f"http://127.0.0.1:{port}"
        yield world


async def test_removed_means_stop_for_good(w: World) -> None:
    w.sessions = [removed]
    await w.run()
    assert w.states == ["connecting", "online", "removed"]
    assert w.pauses == []


async def test_an_old_version_stops_and_says_so(w: World) -> None:
    async def session(line: Line) -> None:
        await line.hear()
        await line.ws.close(4426)

    w.sessions = [session]
    await w.run()
    assert w.states[-1] == "outdated"


async def test_it_tries_again_with_growing_pauses(w: World) -> None:
    async def drop(line: Line) -> None:
        await line.ws.close(1012)

    async def ready_then_drop(line: Line) -> None:
        await line.greet()
        await line.ws.close(1012)

    w.sessions = [*[drop] * 8, ready_then_drop, removed]
    await w.run()
    assert w.pauses == [1, 2, 4, 8, 16, 32, 60, 60, 1]


async def test_a_server_that_is_away_is_only_a_pause(w: World) -> None:
    real, w.url = w.url, "http://127.0.0.1:1"
    w.sessions = [removed]

    async def sleep(seconds: float) -> None:
        w.pauses.append(seconds)
        connection.url = line_url(real)

    connection = Connection(
        w.url, ME, KEY, w.runner, w.journal,
        config=lambda: w.config, on_pause=lambda _: None, on_state=w.states.append, sleep=sleep,
    )  # fmt: skip
    await asyncio.wait_for(connection.run(), WAIT * 2)
    assert w.pauses == [1]
    assert w.states[:2] == ["connecting", "offline"]


async def test_an_order_is_run_and_reported(w: World) -> None:
    heard: list[Any] = []

    async def session(line: Line) -> None:
        await line.greet()
        order = await line.order()
        heard.extend([order.id, await line.hear(), await line.hear()])
        await line.ws.close(4403)

    w.sessions = [session]
    await w.run()
    order_id, first, second = heard
    assert first == Progress(order_id=order_id)
    assert second == Result(order_id=order_id, ok=True, code="ok")
    assert w.machine.did == [("lock",)]


async def test_what_happened_while_away_comes_first(w: World) -> None:
    order_id = uuid4()
    w.journal.begin(order_id, "lock")
    w.journal.finish(Result(order_id=order_id, ok=True, code="ok"))
    w.config = Config(paused=True, sites={"BudByte": "https://budbyte.app"})
    said: list[Any] = []

    async def session(line: Line) -> None:
        said.extend(await line.greet())
        await line.ws.close(4403)

    w.sessions = [session]
    await w.run()
    assert said == [
        Result(order_id=order_id, ok=True, code="ok"),
        Paused(paused=True),
        Catalog(sites=["BudByte"]),
    ]


async def test_the_catalog_has_names_only(w: World, tmp_path: Path) -> None:
    said: list[Any] = []

    async def session(line: Line) -> None:
        said.extend(await line.greet())
        await line.ws.close(4403)

    w.config = Config(
        folders=[tmp_path], apps={"A": tmp_path / "a.exe"}, sites={"B": "https://b.c"}
    )
    w.sessions = [session]
    await w.run()
    assert said == [Catalog(apps=["A"], folders=[tmp_path.name], sites=["B"])]


async def test_pause_from_the_phone(w: World) -> None:
    async def session(line: Line) -> None:
        await line.greet()
        await line.say(Paused(paused=True))
        order = await line.order()
        while not isinstance(got := await line.hear(), Result):
            pass
        assert (got.order_id, got.code) == (order.id, "paused")
        await line.ws.close(4403)

    w.sessions = [session]
    await w.run()
    assert w.config.paused
    assert w.machine.did == []


async def test_the_clock_is_compared_on_connecting(w: World) -> None:
    async def session(line: Line) -> None:
        await line.greet(at=datetime.now(UTC) - timedelta(minutes=5))
        await line.ws.close(4403)

    w.sessions = [session]
    await w.run()
    assert timedelta(minutes=4) < w.runner.clock_offset() < timedelta(minutes=6)


async def test_one_broken_order_does_not_make_the_pc_deaf(
    w: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    accept, broken = w.runner.accept, [True]

    def sometimes(signed: Any) -> Any:
        if broken:
            broken.clear()
            raise OSError("disk")
        return accept(signed)

    monkeypatch.setattr(w.runner, "accept", sometimes)

    async def session(line: Line) -> None:
        await line.greet()
        await line.order()
        second = await line.order()
        heard = [await line.hear(), await line.hear()]
        assert [m.order_id for m in heard] == [second.id, second.id]
        await line.ws.close(4403)

    w.sessions = [session]
    await w.run()
    assert w.errors == []


async def test_a_change_on_the_pc_is_sent_at_once(w: World) -> None:
    ready = asyncio.Event()

    async def session(line: Line) -> None:
        await line.greet()
        ready.set()
        assert await line.hear() == Paused(paused=True)
        assert await line.hear() == Catalog(sites=["B"])
        await line.ws.close(4403)

    w.sessions = [session]
    connection = Connection(
        w.url, ME, KEY, w.runner, w.journal,
        config=lambda: w.config, on_pause=lambda _: None, on_state=w.states.append,
    )  # fmt: skip
    running = asyncio.create_task(connection.run())
    await asyncio.wait_for(ready.wait(), WAIT)
    w.config = Config(paused=True, sites={"B": "https://b.c"})
    connection.changed()
    await asyncio.wait_for(running, WAIT)
    assert w.errors == []


@pytest.mark.parametrize(
    ("server", "line"),
    [
        ("https://api.example.com", "wss://api.example.com/device/ws"),
        ("https://api.example.com/", "wss://api.example.com/device/ws"),
        ("http://127.0.0.1:8000", "ws://127.0.0.1:8000/device/ws"),
        ("http://localhost:8000", "ws://localhost:8000/device/ws"),
    ],
)
def test_the_line_is_encrypted(server: str, line: str) -> None:
    assert line_url(server) == line


@pytest.mark.parametrize(
    "server", ["http://api.example.com", "ftp://x", "http://localhost.evil.com"]
)
def test_an_open_line_over_the_internet_is_refused(server: str) -> None:
    with pytest.raises(ValueError, match="https"):
        line_url(server)
