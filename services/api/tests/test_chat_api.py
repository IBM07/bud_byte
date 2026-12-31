"""POST/GET /chat/messages: SSE stream, error events, history."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import fakeredis
import httpx
import pytest
from asgi_lifespan import LifespanManager

from budbyte_api import repo
from budbyte_api.auth.deps import current_user
from budbyte_api.chat.service import TurnBusy
from budbyte_api.commitments import store
from budbyte_api.deps import get_db
from budbyte_api.graphs import TurnDelta, TurnDone, TurnEvent
from budbyte_api.graphs.app_reply import app_reply
from budbyte_api.graphs.state import ForgetAction
from budbyte_api.llm.types import AllProvidersFailed, QuotaExhausted
from budbyte_api.main import create_app
from budbyte_api.models import Commitment, User
from budbyte_api.routes.chat import _kept_actions  # pyright: ignore[reportPrivateUsage]
from budbyte_api.settings import Settings
from tests.memory_api_env import FakeMemory

USER = User(id=uuid4(), display_name="Ann", timezone="Asia/Dubai", is_admin=False)


class FakeChat:
    def __init__(self) -> None:
        self.script: list[TurnEvent] = []
        self.error: Exception | None = None
        self.calls: list[tuple[str, str, str]] = []
        self.turns: list[dict[str, Any]] = []
        self.zones: list[str] = []

    async def turn(
        self, user_id: str, channel: str, text: str, *, timezone: str = "UTC"
    ) -> AsyncIterator[TurnEvent]:
        self.calls.append((user_id, channel, text))
        self.zones.append(timezone)
        if self.error is not None:
            raise self.error
        for e in self.script:
            yield e

    async def history(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        return self.turns[-limit:]


@pytest.fixture
def chat() -> FakeChat:
    return FakeChat()


@pytest.fixture
async def web(
    settings: Settings,
    fake_redis: fakeredis.FakeAsyncRedis,
    chat: FakeChat,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, redis=fake_redis, chat=chat)  # type: ignore[arg-type]

    async def no_db() -> AsyncIterator[object]:
        yield object()

    async def no_keys(*_a: object, **_k: object) -> list[Any]:
        return []

    monkeypatch.setattr(repo, "list_provider_keys", no_keys)
    monkeypatch.setattr(store, "from_messages", no_keys)
    app.dependency_overrides[current_user] = lambda: USER
    app.dependency_overrides[get_db] = no_db
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


def _events(body: str) -> list[tuple[str, dict[str, Any]]]:
    out: list[tuple[str, dict[str, Any]]] = []
    for block in body.split("\n\n"):
        lines = block.strip().splitlines()
        if not lines or lines[0].startswith(":"):
            continue
        name = lines[0].removeprefix("event: ")
        data = json.loads(lines[1].removeprefix("data: "))
        out.append((name, data))
    return out


async def test_streams_tokens_then_done(web: httpx.AsyncClient, chat: FakeChat) -> None:
    chat.script = [TurnDelta("Hel"), TurnDelta("lo"), TurnDone("m1", "small", "Hello")]
    r = await web.post("/chat/messages", json={"text": "hi"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.headers["cache-control"] == "no-cache"
    assert r.headers["x-accel-buffering"] == "no"
    assert r.text.startswith(": ok\n\n")
    assert _events(r.text) == [
        ("token", {"text": "Hel"}),
        ("token", {"text": "lo"}),
        ("done", {"message_id": "m1", "tier": "small", "chips": [], "actions": []}),
    ]
    assert chat.calls == [(str(USER.id), "web", "hi")]
    assert chat.zones == ["Asia/Dubai"]


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (TurnBusy(), "busy"),
        (QuotaExhausted("no_llm"), "quota"),
        (AllProvidersFailed([]), "providers_down"),
        (RuntimeError("secret internal detail"), "internal"),
    ],
)
async def test_errors_become_error_events(
    web: httpx.AsyncClient, chat: FakeChat, error: Exception, code: str
) -> None:
    chat.error = error
    r = await web.post("/chat/messages", json={"text": "hi"})
    assert r.status_code == 200
    (name, data), *rest = _events(r.text)
    assert (name, data["code"]) == ("error", code)
    assert rest == []
    assert "secret internal detail" not in r.text
    assert data["message"]


@pytest.mark.parametrize("body", [{"text": ""}, {"text": "x" * 4001}, {}])
async def test_text_is_validated(
    web: httpx.AsyncClient, chat: FakeChat, body: dict[str, Any]
) -> None:
    r = await web.post("/chat/messages", json=body)
    assert r.status_code == 422
    assert chat.calls == []


async def test_max_length_text_is_accepted(web: httpx.AsyncClient, chat: FakeChat) -> None:
    chat.script = [TurnDone("m", "full", "ok")]
    r = await web.post("/chat/messages", json={"text": "x" * 4000})
    assert r.status_code == 200


async def test_requires_a_session(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis, chat: FakeChat
) -> None:
    app = create_app(settings, redis=fake_redis, chat=chat)  # type: ignore[arg-type]
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            assert (await c.post("/chat/messages", json={"text": "hi"})).status_code in (401, 503)
            assert (await c.get("/chat/messages")).status_code in (401, 503)


async def test_history_returns_turns_and_tier(web: httpx.AsyncClient, chat: FakeChat) -> None:
    chat.turns = [
        {
            "id": str(i),
            "role": "user",
            "text": f"t{i}",
            "at": "2026-01-01T00:00:00",
            "channel": "web",
        }
        for i in range(5)
    ]
    r = await web.get("/chat/messages", params={"limit": 2})
    assert r.status_code == 200
    body = r.json()
    assert [m["id"] for m in body["messages"]] == ["3", "4"]
    assert body["tier"] in ("full", "small", "no_llm", "queued")


async def test_history_items_carry_actions_defaulting_to_empty(
    web: httpx.AsyncClient, chat: FakeChat
) -> None:
    base = {"role": "buddy", "text": "t", "at": "2026-01-01T00:00:00", "channel": "web"}
    action = {"type": "forget", "memory_id": "mem-1", "label": "my old address", "done": False}
    chat.turns = [{"id": "a", **base}, {"id": "b", **base, "actions": [action]}]
    r = await web.get("/chat/messages")
    assert [m["actions"] for m in r.json()["messages"]] == [[], [action]]


async def test_history_shows_added_todos_under_the_reply_that_followed(
    web: httpx.AsyncClient, chat: FakeChat, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = {"text": "t", "at": "2026-01-01T00:00:00", "channel": "web"}
    roles = {"nudge": "buddy", "ask": "user", "reply": "buddy", "later": "buddy"}
    chat.turns = [{"id": i, "role": r, **base} for i, r in roles.items()]
    row = Commitment(id=uuid4(), title="Call Sam", due_kind="none", source_message_id="ask")

    async def from_messages(_db: object, user_id: object, ids: list[str]) -> list[Commitment]:
        assert (user_id, ids) == (USER.id, ["ask"])
        return [row]

    monkeypatch.setattr(store, "from_messages", from_messages)
    messages = (await web.get("/chat/messages")).json()["messages"]
    assert [m["id"] for m in messages if m["actions"]] == ["reply"]
    assert messages[2]["actions"] == [
        {
            "type": "todo",
            "commitment_id": str(row.id),
            "label": "Call Sam",
            "due_at": None,
            "due_kind": "none",
        }
    ]


async def test_done_event_carries_the_turn_actions(web: httpx.AsyncClient, chat: FakeChat) -> None:
    action = ForgetAction(type="forget", memory_id="mem-1", label="my old address")
    chat.script = [TurnDone("m1", "full", "ok", actions=(action,))]
    r = await web.post("/chat/messages", json={"text": "hi"})
    [(name, data)] = _events(r.text)
    assert name == "done"
    assert data["actions"] == [{**action, "done": False}]


OPEN_DATA = {"type": "open", "page": "settings_data"}


@pytest.mark.parametrize("asked", ["export my data", "delete my account", "/export"])
async def test_export_and_delete_answers_link_to_settings(
    web: httpx.AsyncClient, chat: FakeChat, asked: str
) -> None:
    text = app_reply(asked, "web")
    assert text is not None
    chat.script = [TurnDone("m1", "full", text)]
    [(_, done)] = _events((await web.post("/chat/messages", json={"text": asked})).text)
    assert done["actions"] == [OPEN_DATA]
    base = {"text": text, "at": "2026-01-01T00:00:00", "channel": "web"}
    chat.turns = [{"id": "u", "role": "user", **base}, {"id": "b", "role": "buddy", **base}]
    messages = (await web.get("/chat/messages")).json()["messages"]
    assert [m["actions"] for m in messages] == [[], [OPEN_DATA]]  # only under the buddy's answer


async def test_other_answers_have_no_settings_link(web: httpx.AsyncClient, chat: FakeChat) -> None:
    for text in (app_reply("/todos", "web"), "Open Settings to change that."):
        assert text is not None
        chat.script = [TurnDone("m1", "full", text)]
        [(_, done)] = _events((await web.post("/chat/messages", json={"text": "hi"})).text)
        assert done["actions"] == []


async def test_history_says_which_forget_buttons_were_used() -> None:
    memory = FakeMemory()
    left, gone = memory.seed(USER.id, "tea").id, uuid4()
    turn: Any = {
        "id": "a",
        "actions": [{"type": "forget", "memory_id": str(i), "label": "x"} for i in (left, gone)],
    }
    kept = await _kept_actions(memory, USER, [turn])  # type: ignore[arg-type]
    assert [a["done"] for a in kept["a"]] == [False, True]
    assert "done" not in turn["actions"][0]  # the saved chat is not touched
    # Replaced by a correction since: neither "Forgotten" nor a button that finds nothing.
    memory.superseded.add(gone)
    kept = await _kept_actions(memory, USER, [turn])  # type: ignore[arg-type]
    assert [a["memory_id"] for a in kept["a"]] == [str(left)]


async def test_history_limit_is_bounded(web: httpx.AsyncClient) -> None:
    assert (await web.get("/chat/messages", params={"limit": 0})).status_code == 422
    assert (await web.get("/chat/messages", params={"limit": 1000})).status_code == 422


async def test_openapi_documents_the_sse_route(web: httpx.AsyncClient) -> None:
    spec = (await web.get("/openapi.json")).json()
    post = spec["paths"]["/chat/messages"]["post"]
    assert "text/event-stream" in post["responses"]["200"]["content"]


async def test_turn_finishes_even_if_the_client_disconnects() -> None:
    """Closing the tab mid-reply must not cancel the turn (the reply still gets saved)."""
    import asyncio
    from typing import cast

    from budbyte_api.chat.service import ChatService
    from budbyte_api.graphs import TurnDelta, TurnDone
    from budbyte_api.routes import chat as chat_routes

    gate = asyncio.Event()
    finished = asyncio.Event()

    class SlowChat:
        async def turn(self, user_id: str, channel: str, text: str, **_kw: str):  # type: ignore[no-untyped-def]
            yield TurnDelta("Hel")
            await gate.wait()
            yield TurnDelta("lo")
            finished.set()
            yield TurnDone(message_id="m1", tier="full", text="Hello")

    stream = chat_routes._stream(cast(ChatService, SlowChat()), "u1", "hi", "UTC")  # pyright: ignore[reportPrivateUsage]
    assert await anext(stream) == ": ok\n\n"
    assert "Hel" in await anext(stream)
    await stream.aclose()  # the client went away
    gate.set()
    await asyncio.wait_for(finished.wait(), 5)
    detached = chat_routes._DETACHED  # pyright: ignore[reportPrivateUsage]
    await asyncio.wait_for(asyncio.gather(*detached), 5)
