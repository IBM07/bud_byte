"""To-do and activity routes: checks, status codes and time zones. Queries run in CI."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import fakeredis
import httpx
import pytest
from asgi_lifespan import LifespanManager

from budbyte_api.auth.deps import current_user
from budbyte_api.commitments.types import DuplicateCommitment, InvalidCommitment, NewCommitment
from budbyte_api.deps import get_db
from budbyte_api.main import create_app
from budbyte_api.memory.store import encode_cursor
from budbyte_api.models import Activity, Commitment
from budbyte_api.nudges import activity
from budbyte_api.routes.commitments import TODO_WRITE_LIMIT, commitment_service
from budbyte_api.settings import Settings

USER = SimpleNamespace(id=uuid4(), timezone="Asia/Kolkata")
NOW = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
ORIGIN = {"Origin": "http://localhost:3000"}


def _row(**kw: Any) -> Commitment:
    base: dict[str, Any] = {
        "id": uuid4(),
        "title": "Call Sam",
        "due_kind": "none",
        "status": "open",
        "source_channel": "web",
        "created_at": NOW,
    }
    return Commitment(**{**base, **kw})


class Todos:
    def __init__(self) -> None:
        self.row = _row()
        self.calls: list[Any] = []
        self.error: Exception | None = None
        self.created = True
        self.following: Commitment | None = None

    def now(self) -> datetime:
        return NOW

    def _mine(self, user_id: UUID, cid: UUID, *call: Any) -> Commitment | None:
        assert user_id == USER.id
        self.calls.append(call)
        if self.error:
            raise self.error
        return self.row if cid == self.row.id else None

    async def add(self, user_id: UUID, new: NewCommitment, *, tz: str) -> tuple[Commitment, bool]:
        self._mine(user_id, self.row.id, new)
        return self.row, self.created

    async def update(self, user_id: UUID, cid: UUID, changes: dict[str, Any], *, tz: str) -> Any:
        return self._mine(user_id, cid, changes)

    async def snooze(self, user_id: UUID, cid: UUID, until: datetime) -> Any:
        return self._mine(user_id, cid, "snooze", until)

    async def reopen(self, user_id: UUID, cid: UUID) -> Any:
        return self._mine(user_id, cid, "reopen")

    async def complete(self, user_id: UUID, cid: UUID, *, tz: str) -> Any:
        row = self._mine(user_id, cid, "complete", tz)
        return (row, self.following) if row else None

    async def remove(self, user_id: UUID, cid: UUID) -> bool:
        return self._mine(user_id, cid, "remove") is not None

    async def page(self, _user: UUID, *, done: bool, limit: int, after: Any) -> Any:
        self.calls.append((done, limit, after))
        return [self.row], "next"


@pytest.fixture
def todos() -> Todos:
    return Todos()


@pytest.fixture
async def web(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis, todos: Todos
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, redis=fake_redis)

    async def no_db() -> AsyncIterator[object]:
        yield object()

    app.dependency_overrides[current_user] = lambda: USER
    app.dependency_overrides[get_db] = no_db
    app.dependency_overrides[commitment_service] = lambda: todos
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test", headers=ORIGIN
        ) as c:
            yield c


async def test_list_filters_and_pages(web: httpx.AsyncClient, todos: Todos) -> None:
    r = await web.get("/commitments")
    assert r.json()["next_cursor"] == "next"
    assert r.json()["items"][0]["title"] == "Call Sam"
    cursor = encode_cursor(NOW, todos.row.id)
    await web.get("/commitments", params={"status": "done", "limit": 5, "cursor": cursor})
    assert todos.calls == [(False, 100, None), (True, 5, (NOW, todos.row.id))]
    assert (await web.get("/commitments", params={"cursor": "nope"})).status_code == 422


async def test_add_stores_dates_as_local_midnight(web: httpx.AsyncClient, todos: Todos) -> None:
    body = {"title": "Rent", "due_at": "2026-12-30T10:00:00+05:30", "due_kind": "date"}
    assert (await web.post("/commitments", json=body)).status_code == 201
    [(new,)] = todos.calls
    assert new.due_at == datetime(2026, 12, 29, 18, 30, tzinfo=UTC)
    assert (new.origin, new.source_channel) == ("manual", "web")
    todos.created = False
    assert (await web.post("/commitments", json={"title": "Rent"})).status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": None},
        {"title": ""},
        {"due_at": None},
        {"due_at": "2026-12-30T10:00:00", "due_kind": "datetime"},
        {"status": "snoozed"},
        {"status": "done", "title": "x"},
        {"snoozed_until": "2026-12-28T11:00:00Z"},
        {"recurrence": {"freq": "weekly"}},
        {"user_id": str(uuid4())},
    ],
)
async def test_bad_edits_are_rejected(
    web: httpx.AsyncClient, todos: Todos, body: dict[str, Any]
) -> None:
    r = await web.patch(f"/commitments/{todos.row.id}", json=body)
    assert r.status_code == 422
    assert todos.calls == []


async def test_edits_pass_only_what_was_sent(web: httpx.AsyncClient, todos: Todos) -> None:
    url = f"/commitments/{todos.row.id}"
    await web.patch(url, json={"title": "New", "context": None})
    await web.patch(url, json={"due_at": None, "due_kind": "none"})
    await web.patch(url, json={"recurrence": None})
    await web.patch(url, json={"snoozed_until": "2026-12-28T13:00:00Z"})
    await web.patch(url, json={"status": "open"})
    assert todos.calls == [
        ({"title": "New", "context": None},),
        ({"due_at": None, "due_kind": "none"},),
        ({"recurrence": None},),
        ("snooze", NOW.replace(hour=13)),
        ("reopen",),
    ]


async def test_completing_a_repeat_returns_the_next_one(
    web: httpx.AsyncClient, todos: Todos
) -> None:
    url = f"/commitments/{todos.row.id}"
    assert (await web.patch(url, json={"status": "done"})).json()["following"] is None
    todos.following = _row(title="Again")
    r = await web.patch(url, json={"status": "done"})
    assert r.json()["following"]["title"] == "Again"
    assert todos.calls[-1] == ("complete", "Asia/Kolkata")


async def test_errors_and_missing_rows(web: httpx.AsyncClient, todos: Todos) -> None:
    gone = f"/commitments/{uuid4()}"
    assert (await web.patch(gone, json={"status": "done"})).status_code == 404
    assert (await web.patch(gone, json={"title": "x"})).status_code == 404
    assert (await web.delete(gone)).status_code == 404
    assert (await web.delete(f"/commitments/{todos.row.id}")).status_code == 204
    todos.error = DuplicateCommitment()
    r = await web.patch(f"/commitments/{todos.row.id}", json={"title": "x"})
    assert (r.status_code, r.json()) == (409, {"error": "duplicate"})
    todos.error = InvalidCommitment("a to-do needs a title")
    assert (await web.post("/commitments", json={"title": " "})).status_code == 422


async def test_writes_are_rate_limited(web: httpx.AsyncClient, todos: Todos) -> None:
    url = f"/commitments/{todos.row.id}"
    codes = [(await web.delete(url)).status_code for _ in range(TODO_WRITE_LIMIT + 1)]
    assert codes[-2:] == [204, 429]
    assert (await web.get("/commitments")).status_code == 200


async def test_without_a_database_the_routes_are_unavailable(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis
) -> None:
    app = create_app(settings, redis=fake_redis)
    app.dependency_overrides[current_user] = lambda: USER
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            assert (await c.get("/commitments")).status_code == 503


async def test_activity(web: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    row = Activity(id=uuid4(), at=NOW, kind="nudge", title="Call Sam", channel="web")

    async def page(_db: Any, user_id: UUID, *, limit: int, after: Any) -> Any:
        assert (user_id, limit, after) == (USER.id, 100, None)
        return [row], None

    monkeypatch.setattr(activity, "page", page)
    r = await web.get("/activity")
    assert r.json()["next_cursor"] is None
    assert (r.json()["items"][0]["title"], r.json()["items"][0]["outcome"]) == ("Call Sam", None)
    assert (await web.get("/activity", params={"cursor": "x"})).status_code == 422
