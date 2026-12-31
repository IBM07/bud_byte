"""The program behind the icon: paired or not, paused or not, and never in two minds."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from machine import FakeMachine

from budbyte_daemon import words
from budbyte_daemon.config import Config
from budbyte_daemon.connection import State
from budbyte_daemon.engine import Engine, Status
from budbyte_daemon.keys import MemoryKeys
from budbyte_daemon.pairing import Identity, PairingError
from budbyte_protocol.actions import action_kinds
from budbyte_protocol.messages import Result
from budbyte_protocol.signing import public_key_to_text

WAIT = 5.0
SERVER_KEY = public_key_to_text(Ed25519PrivateKey.generate().public_key())


def _identity(owner: str = "Sam") -> Identity:
    return Identity(
        server="https://a.example.com", device_id=uuid4(), server_key=SERVER_KEY, owner=owner
    )


class Line:
    """Stands in for ``Connection``: stays up until told how it ends."""

    def __init__(self, on_state: Callable[[State], None]) -> None:
        self.on_state = on_state
        self.end: asyncio.Future[State] = asyncio.get_running_loop().create_future()
        self.changes = 0

    def changed(self) -> None:
        self.changes += 1

    async def run(self) -> None:
        self.on_state("online")
        self.on_state(await self.end)


class World:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.keys = MemoryKeys()
        self.machine = FakeMachine()
        self.lines: list[Line] = []
        self.seen: list[Status] = []
        self.notices: list[str] = []
        self.answer: Identity | Exception = _identity()
        self.engine = self.make()

    def make(self) -> Engine:
        def line(on_state: Callable[[State], None], **_: Any) -> Any:
            self.lines.append(Line(on_state))
            return self.lines[-1]

        async def pair(*_: Any, show: Callable[[str, str], None], **__: Any) -> Identity:
            show("ABCD-EFGH", "42")
            if isinstance(self.answer, Exception):
                raise self.answer
            self.keys.save(self.answer.device_id, Ed25519PrivateKey.generate())
            return self.answer

        return Engine(
            self.folder, self.keys, self.machine, server="https://a.example.com",
            on_change=self.seen.append, on_notice=self.notices.append,
            make_line=line, pair_with=pair,
        )  # fmt: skip

    def paired(self) -> Identity:
        identity = _identity()
        self.engine.identities.save(identity)
        self.keys.save(identity.device_id, Ed25519PrivateKey.generate())
        return identity


@pytest.fixture
def w(tmp_path: Path) -> World:
    return World(tmp_path)


async def until(check: Callable[[], Any]) -> None:
    async with asyncio.timeout(WAIT):
        while not check():  # noqa: ASYNC110 - the thing checked has no event
            await asyncio.sleep(0)


def unseen(_code: str, _number: str) -> None: ...


class Running:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    async def __aenter__(self) -> None:
        self.task = asyncio.create_task(self.engine.run())
        await asyncio.sleep(0)

    async def __aexit__(self, *_: object) -> None:
        self.engine.quit()
        await asyncio.wait_for(self.task, WAIT)


async def test_unpaired_it_only_waits(w: World) -> None:
    async with Running(w.engine):
        await asyncio.sleep(0.01)
        assert w.lines == []
        assert w.engine.status == Status("unpaired", None, paused=False)


async def test_pairing_shows_the_code_then_connects(w: World) -> None:
    shown: list[tuple[str, str]] = []
    async with Running(w.engine):
        w.engine.pair("Desk PC", lambda code, number: shown.append((code, number)))
        await until(lambda: w.engine.status.state == "online")
        assert shown == [("ABCD-EFGH", "42")]
        assert w.engine.status.owner == "Sam"
        assert w.engine.identities.load() == w.answer


@pytest.mark.parametrize("error", [PairingError("denied"), OSError("no network")])
async def test_a_failed_pairing_says_so_and_can_be_tried_again(w: World, error: Exception) -> None:
    good, w.answer = w.answer, error
    async with Running(w.engine):
        w.engine.pair("Desk PC", unseen)
        await until(lambda: w.engine.status.problem)
        assert w.engine.status.state == "unpaired"
        w.answer = good
        w.engine.pair("Desk PC", unseen)
        await until(lambda: w.engine.status.state == "online")
        assert w.engine.status.problem is None


async def test_removed_from_the_phone_forgets_everything(w: World) -> None:
    identity = w.paired()
    w.engine.save(Config(sites={"B": "https://b.com"}))
    async with Running(w.engine):
        await until(lambda: w.lines)
        w.lines[0].end.set_result("removed")
        await until(lambda: w.engine.status.state == "unpaired")
        assert w.engine.identities.load() is None
        assert w.keys.load(identity.device_id) is None
        assert w.engine.config.sites  # the lists are the owner's work; they stay
        assert w.notices == [words.REMOVED]


async def test_an_outdated_program_stops_and_says_so(w: World) -> None:
    identity = w.paired()
    async with Running(w.engine):
        await until(lambda: w.lines)
        w.lines[0].end.set_result("outdated")
        await until(lambda: w.engine.status.state == "outdated")
        await asyncio.sleep(0.01)
        assert len(w.lines) == 1
        assert w.engine.identities.load() == identity
        assert w.notices == [words.OUTDATED]


async def test_unpairing_here_ends_the_line_and_forgets(w: World) -> None:
    identity = w.paired()
    async with Running(w.engine):
        await until(lambda: w.engine.status.state == "online")
        order_id = uuid4()
        w.engine.journal.begin(order_id, "find_file")
        w.engine.journal.finish(Result(order_id=order_id, ok=True, code="ok"))
        w.engine.unpair()
        await until(lambda: w.engine.status.state == "unpaired")
        assert w.keys.load(identity.device_id) is None
        # Whoever pairs this PC next must not get what it found for the last one.
        assert w.engine.journal.to_report() == []
        assert w.engine.journal.recent() == []


async def test_a_lost_key_means_pairing_again(w: World) -> None:
    w.engine.identities.save(_identity())
    async with Running(w.engine):
        await until(lambda: w.engine.identities.load() is None)
        assert w.lines == []


async def test_a_change_here_is_saved_and_sent(w: World) -> None:
    w.paired()
    async with Running(w.engine):
        await until(lambda: w.engine.status.state == "online")
        w.engine.set_paused(True)
        await until(lambda: w.lines[0].changes == 1)
        assert w.engine.status.paused
    assert w.make().config.paused


def test_notices_never_hold_a_name() -> None:
    for kind in action_kinds():
        for code in ("ok", "not_allowed", "error", "paused"):
            assert words.notice(kind, code)
            assert words.entry(kind, code)
    assert words.notice("lock", "ok") == "Locked this PC"
    assert "didn't" in words.notice("open_site", "not_allowed")
