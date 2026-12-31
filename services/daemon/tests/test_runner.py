"""An order runs once, in time, and its report tells the truth."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from machine import FakeMachine

from budbyte_daemon.config import Config
from budbyte_daemon.files import find
from budbyte_daemon.journal import Journal
from budbyte_daemon.runner import Runner
from budbyte_protocol.actions import (
    Action,
    FindFile,
    Lock,
    Media,
    OpenApp,
    OpenFolder,
    OpenSite,
    Status,
    Volume,
)
from budbyte_protocol.messages import Result
from budbyte_protocol.signing import Order, SignedOrder, sign_order, sign_text

NOW = datetime(2026, 12, 31, 9, 0, tzinfo=UTC)
SERVER = Ed25519PrivateKey.generate()
ME = uuid4()


class Pc:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.machine = FakeMachine()
        self.config = Config()
        self.time = NOW
        self.uptime = 0.0
        self.start()

    def start(self) -> None:
        """As after a restart of the program."""
        self.journal = Journal(self.folder / "journal.db", now=lambda: self.time)
        self.runner = Runner(
            ME, SERVER.public_key(), self.journal, self.machine,
            config=lambda: self.config, now=lambda: self.time, clock=lambda: self.uptime,
        )  # fmt: skip

    def order(self, action: Action, **kw: Any) -> SignedOrder:
        base: dict[str, Any] = {
            "id": uuid4(),
            "device_id": ME,
            "action": action,
            "issued_at": NOW,
            "expires_at": NOW + timedelta(seconds=60),
        }
        return sign_order(SERVER, Order(**{**base, **kw}))

    def run(self, action: Action, **kw: Any) -> Result:
        got = self.runner.run(self.order(action, **kw))
        assert got is not None
        return got


@pytest.fixture
def pc(tmp_path: Path) -> Pc:
    return Pc(tmp_path)


def test_each_action_does_that_and_only_that(pc: Pc, tmp_path: Path) -> None:
    app = tmp_path / "app.exe"
    app.write_bytes(b"MZ")
    pc.config = Config(folders=[tmp_path], apps={"App": app}, sites={"B": "https://b.com"})
    wanted: list[tuple[Action, tuple[Any, ...]]] = [
        (Lock(), ("lock",)),
        (Volume(op="mute"), ("mute", True)),
        (Volume(op="unmute"), ("mute", False)),
        (Volume(op="set", level=0), ("volume", 0)),
        (Media(op="play_pause"), ("media", "play_pause")),
        (OpenApp(name="App"), ("app", app)),
        (OpenFolder(name=tmp_path.name), ("folder", tmp_path.resolve())),
        (OpenSite(name="B"), ("site", "https://b.com")),
    ]
    for action, _ in wanted:
        assert pc.run(action).ok, action
    assert pc.machine.did == [did for _, did in wanted]


def test_status_says_whether_it_is_locked(pc: Pc) -> None:
    pc.machine.locked = True
    assert pc.run(Status()).data == {"locked": True}


def test_a_replayed_order_runs_once(pc: Pc) -> None:
    order = pc.order(Lock())
    assert pc.runner.run(order) is not None
    assert pc.runner.run(order) is None
    pc.start()
    assert pc.runner.run(order) is None
    assert pc.machine.did == [("lock",)]


def test_an_order_that_comes_too_late_does_nothing(pc: Pc) -> None:
    order = pc.order(Lock())
    pc.time = NOW + timedelta(seconds=60)
    got = pc.runner.run(order)
    assert got is not None
    assert (got.ok, got.code) == (False, "expired")
    assert pc.machine.did == []


@pytest.mark.parametrize("minutes", [-5, 5])
def test_a_wrong_clock_is_named_as_the_reason(pc: Pc, minutes: int) -> None:
    pc.time = NOW + timedelta(minutes=minutes)
    pc.runner.server_time(NOW)
    assert pc.run(Lock()).code == "clock_off"
    assert pc.machine.did == []
    pc.time = NOW + timedelta(seconds=29)  # set right again, on the same connection
    assert pc.run(Lock()).ok


def test_time_that_passes_is_not_a_wrong_clock(pc: Pc) -> None:
    pc.runner.server_time(NOW)
    pc.time, pc.uptime = NOW + timedelta(hours=3), 3 * 3600.0
    later = {"issued_at": pc.time, "expires_at": pc.time + timedelta(seconds=60)}
    assert pc.run(Lock(), **later).ok


def test_an_unexpected_error_while_checking_is_reported(
    pc: Pc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pc.config = Config(apps={"App": tmp_path / "app.exe"})

    def denied(_self: Path, **_kw: Any) -> bool:
        raise PermissionError("C:/secret")

    monkeypatch.setattr(Path, "is_file", denied)
    assert pc.run(OpenApp(name="App")).code == "error"


def test_a_stranger_gets_no_answer(pc: Pc) -> None:
    forged = pc.order(Lock())
    bad = SignedOrder(payload=forged.payload, signature=sign_text(SERVER, forged.payload))
    other = pc.order(Lock(), device_id=uuid4())
    assert pc.runner.run(bad) is None
    assert pc.runner.run(other) is None
    assert pc.machine.did == []
    assert pc.journal.to_report() == []


def test_an_action_from_a_newer_server(pc: Pc) -> None:
    payload = pc.order(Lock()).payload.replace('"lock"', '"fly"')
    order = SignedOrder(payload=payload, signature=sign_text(SERVER, "budbyte-order-v1:" + payload))
    got = pc.runner.run(order)
    assert got is not None
    assert got.code == "unsupported"


def test_paused_does_nothing_at_all(pc: Pc) -> None:
    pc.config = Config(paused=True)
    assert pc.run(Lock()).code == "paused"
    assert pc.machine.did == []


def test_what_is_not_allowed_is_refused_even_when_signed(pc: Pc) -> None:
    assert pc.run(OpenSite(name="bank")).code == "not_allowed"
    assert pc.machine.did == []


def test_an_error_is_reported_without_its_details(pc: Pc) -> None:
    pc.machine.broken = True
    got = pc.run(Lock())
    assert (got.ok, got.code, got.data) == (False, "error", {})


def test_a_crash_in_the_middle_is_unknown_after_the_restart(pc: Pc) -> None:
    order_id = uuid4()
    assert pc.journal.begin(order_id, "lock")
    assert pc.journal.to_report() == []  # it may still be running
    pc.start()
    (late,) = pc.journal.to_report()
    assert (late.order_id, late.ok, late.code) == (order_id, False, "unknown")
    pc.journal.reported(order_id)
    pc.start()
    assert not pc.journal.begin(order_id, "lock")


def test_a_result_is_repeated_until_it_surely_arrived(pc: Pc) -> None:
    got = pc.run(Lock())
    assert pc.journal.to_report() == [got]
    pc.journal.reported(got.order_id)
    assert pc.journal.to_report() == [got]  # sent, but the line may have died under it
    pc.time = NOW + timedelta(minutes=11)
    assert pc.journal.to_report() == []


def test_recent_actions_are_listed_newest_first(pc: Pc) -> None:
    pc.run(Lock())
    pc.time = NOW + timedelta(seconds=5)
    pc.run(OpenSite(name="bank"))
    assert [(r.kind, r.code) for r in pc.journal.recent()] == [
        ("open_site", "not_allowed"),
        ("lock", "ok"),
    ]


# --- finding files ---


@pytest.mark.parametrize(
    ("name", "query"),
    [
        ("Rechnung März.pdf", "rechnung märz"),
        ("Rechnung März.pdf", "MÄRZ pdf"),
        ("चालान.pdf", "चालान"),
        ("فاتورة.pdf", "فاتورة"),
        ("invoice_2026-march.PDF", "march invoice"),
    ],
)
def test_names_in_any_language_are_found(pc: Pc, tmp_path: Path, name: str, query: str) -> None:
    home = tmp_path / "Downloads"
    (home / "deep").mkdir(parents=True)
    (home / "deep" / name).write_text("x")
    (home / "other.txt").write_text("x")
    pc.config = Config(folders=[home])
    got = pc.run(FindFile(query=query))
    assert got.data == {
        "files": [{"name": name, "folder": "Downloads"}],
        "more": False,
        "unread": [],
    }


def test_a_search_stops_after_five(tmp_path: Path) -> None:
    for i in range(9):
        (tmp_path / f"note {i}.txt").write_text("x")
    found = find("note", {"T": tmp_path}, clock=lambda: 0.0)
    assert (len(found.files), found.more) == (5, True)


def test_a_search_stops_after_ten_seconds(tmp_path: Path) -> None:
    for i in range(3):
        (tmp_path / f"note {i}.txt").write_text("x")
    times = iter([0.0, 1.0, 2.0, 10.0, 11.0, 12.0])
    found = find("note", {"T": tmp_path}, clock=lambda: next(times))
    assert (len(found.files), found.more) == (1, True)


def test_a_search_says_which_folder_it_could_not_read(tmp_path: Path) -> None:
    (tmp_path / "note.txt").write_text("x")
    found = find("note", {"USB": tmp_path / "unplugged", "T": tmp_path})
    assert ([f.name for f in found.files], found.unread) == (["note.txt"], ["USB"])
    assert find("note", {"T": tmp_path}).unread == []


def test_a_search_never_names_a_secret(tmp_path: Path) -> None:
    (tmp_path / ".ssh").mkdir()
    for name in (".env", "my.pem", "id_rsa", ".ssh/my notes.txt"):
        (tmp_path / name).write_text("x")
    for query in ("env", "my", "id"):
        assert find(query, {"T": tmp_path}).files == []


def test_a_search_with_nothing_to_look_for(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("x")
    assert find("   ", {"T": tmp_path}).files == []
