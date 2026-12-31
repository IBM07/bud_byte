"""The real PC program and the real server code, over a real WebSocket. Only the database and
the PC itself are fake."""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import fakeredis
import pytest
import uvicorn
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI

from budbyte_api.desktop import hub, presence, service, tell
from budbyte_api.desktop.hub import Hub
from budbyte_api.desktop.service import Asked, DesktopService, Started
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.routes.devices import line_router
from budbyte_api.settings import Settings
from budbyte_daemon.config import Config
from budbyte_daemon.connection import Connection
from budbyte_daemon.journal import Journal
from budbyte_daemon.runner import Runner
from budbyte_protocol.actions import FindFile, Lock
from budbyte_protocol.signing import public_key_to_text
from tests.desktop_fakes import FakeStore

ME: Any = SimpleNamespace(id=uuid4(), is_admin=True)
SERVER = Ed25519PrivateKey.generate()
PC = Ed25519PrivateKey.generate()


def _now() -> datetime:
    return datetime.now(UTC)


class Desk:
    """The PC. ``hold`` keeps a lock from finishing until it is set."""

    def __init__(self) -> None:
        self.locks = 0
        self.begun = threading.Event()
        self.hold = threading.Event()
        self.hold.set()

    def lock(self) -> None:
        self.begun.set()
        assert self.hold.wait(5)
        self.locks += 1

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"the PC was asked to {name}")


class World:
    def __init__(self, settings: Settings, redis: Any, keys: RedisKeys, folder: Path) -> None:
        self.settings, self.redis, self.keys, self.folder = settings, redis, keys, folder
        self.store = FakeStore()
        self.pc = self.store.pc(ME.id, public_key=public_key_to_text(PC.public_key()))
        self.pc.paired_at = _now()
        self.desk = DesktopService(self.store.scope, redis, keys, "admin", _now)
        self.machine: Any = Desk()
        self.config = Config(folders=[folder])
        self.states: list[str] = []
        self.port = 0

    async def serve(self) -> Callable[[], Any]:
        """Start a server; returns how to stop it."""
        app = FastAPI()
        app.include_router(line_router)
        line = Hub(self.store.scope, self.redis, self.keys, SERVER, now=_now)
        app.state.settings, app.state.redis, app.state.keys = self.settings, self.redis, self.keys
        app.state.hub = line
        line.start()
        config = uvicorn.Config(app, host="127.0.0.1", port=self.port, log_config=None)
        server = uvicorn.Server(config)
        server.install_signal_handlers = lambda: None  # type: ignore[attr-defined]
        running = asyncio.create_task(server.serve())
        await until(lambda: server.started)
        self.port = server.servers[0].sockets[0].getsockname()[1]

        async def stop() -> None:
            await line.stop()
            server.should_exit = True
            await running

        return stop

    def connect(self) -> asyncio.Task[None]:
        journal = Journal(self.folder / "journal.db", now=_now)
        runner = Runner(
            self.pc.id, SERVER.public_key(), journal, self.machine,
            config=lambda: self.config, now=_now,
        )  # fmt: skip

        async def soon(_seconds: float) -> None:
            await asyncio.sleep(0.02)

        connection = Connection(
            f"http://127.0.0.1:{self.port}", self.pc.id, PC, runner, journal,
            config=lambda: self.config, on_pause=lambda _: None, on_state=self.states.append,
            sleep=soon,
        )  # fmt: skip
        return asyncio.create_task(connection.run())

    async def online(self) -> bool:
        return self.pc.id in await presence.online(self.redis, self.keys, [self.pc.id])

    async def ask(self, action: Any) -> Any:
        how: dict[str, Any] = {"channel": "telegram", "reason": "r", "chat_id": 5}
        return await self.desk.request(ME, self.pc, action, **how)

    async def told(self) -> list[str]:
        raw: list[str] = await self.redis.lrange(self.keys.queue("interactive"), 0, -1)
        return [json.loads(r)["text"] for r in raw]


async def until(check: Callable[[], Any]) -> None:
    async with asyncio.timeout(5):
        while True:
            got = check()
            if await got if asyncio.iscoroutine(got) else got:
                return
            await asyncio.sleep(0.005)


@pytest.fixture
def w(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> World:  # fmt: skip
    world = World(settings, fake_redis, keys, tmp_path)
    for module in (hub, service, tell):
        monkeypatch.setattr(module, "store", world.store)
    monkeypatch.setattr(service.activity, "add", world.store.add_activity)
    return world


async def test_ask_approve_do_report_remove(w: World) -> None:
    (w.folder / "Rechnung März.pdf").write_text("x")
    stop = await w.serve()
    running = w.connect()
    await until(w.online)
    assert w.pc.catalog["folders"] == [w.folder.name]

    found = await w.ask(FindFile(query="märz"))
    assert isinstance(found, Started)
    await until(w.told)
    assert "Rechnung März.pdf" in (await w.told())[0]

    asked = await w.ask(Lock())
    assert isinstance(asked, Asked)
    await asyncio.sleep(0.05)
    assert w.machine.locks == 0  # nothing before the yes
    await w.desk.decide(ME.id, asked.action.id, approve=True, always=False, via="telegram")
    await until(lambda: asked.action.status == "done")
    assert w.machine.locks == 1

    assert await w.desk.remove(ME.id, w.pc.id)
    await asyncio.wait_for(running, 5)
    assert w.states == ["connecting", "online", "removed"]
    await stop()


async def test_a_new_server_in_the_middle_of_an_action(w: World) -> None:
    stop = await w.serve()
    running = w.connect()
    await until(w.online)
    w.machine.hold.clear()
    asked = await w.ask(Lock())
    await w.desk.decide(ME.id, asked.action.id, approve=True, always=False, via="telegram")
    await until(w.machine.begun.is_set)
    await stop()
    stop = await w.serve()
    await until(lambda: w.states.count("online") == 2)
    w.machine.hold.set()
    await until(lambda: asked.action.status == "done")
    await until(w.told)
    assert w.machine.locks == 1
    assert len(await w.told()) == 1
    running.cancel()
    await asyncio.gather(running, return_exceptions=True)
    await stop()
