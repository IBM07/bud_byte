"""Export and account deletion without a database (the real run: test_account_integration)."""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

import fakeredis
import httpx
import pytest
from asgi_lifespan import LifespanManager
from langgraph.checkpoint.memory import InMemorySaver
from redis.exceptions import RedisError

from budbyte_api import repo
from budbyte_api.account import delete as account_delete
from budbyte_api.account.delete import delete_account, is_phrase
from budbyte_api.account.export import FILES, HIDDEN_COLUMNS, file_name, pack
from budbyte_api.auth.deps import current_user
from budbyte_api.chat.service import AccountDeleted, ChatService, TurnBusy
from budbyte_api.deps import get_db
from budbyte_api.desktop import presence
from budbyte_api.graphs.state import Turn
from budbyte_api.main import create_app
from budbyte_api.models import Base, User
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.telegram import account_commands
from budbyte_api.telegram.client import TelegramClient
from budbyte_api.telegram.commands import CommandContext
from budbyte_api.worker import handle_job
from tests.test_graph import FakeGateway, make_graph

NOW = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
ORIGIN = {"Origin": "http://localhost:3000"}
TG_ID = 4242424242
PC_ID = uuid4()


@asynccontextmanager
async def _scope() -> AsyncGenerator[Any]:
    yield object()


def _chat(redis: Any, keys: RedisKeys) -> ChatService:
    return ChatService(make_graph(FakeGateway(), InMemorySaver()), redis, keys)


async def _say(chat: ChatService, user: UUID, text: str) -> None:
    async for _ in chat.turn(str(user), "web", text):
        pass


# --- what is covered ------------------------------------------------------------------------


def test_every_table_with_user_data_is_exported_and_deleted() -> None:
    """A new table must be added to the export, and go away with its user."""
    exported = {model.__tablename__ for parts in FILES.values() for _, model in parts}
    assert exported == set(Base.metadata.tables) - {"magic_links"}
    for name in exported - {"users"}:
        owner = Base.metadata.tables[name].c.user_id
        assert [(fk.column.table.name, fk.ondelete) for fk in owner.foreign_keys] == [
            ("users", "CASCADE")
        ]


def test_secrets_stay_out_of_the_export() -> None:
    names = {c.name for t in Base.metadata.tables.values() for c in t.columns}
    secretive = {n for n in names if any(w in n for w in ("hash", "cipher", "token", "embed"))}
    counters = {"prompt_tokens", "completion_tokens"}
    assert secretive - counters <= HIDDEN_COLUMNS


def test_the_zip_holds_a_text_to_read_and_the_data() -> None:
    files: dict[str, dict[str, list[dict[str, Any]]]] = {
        name: {key: [] for key, _ in parts} for name, parts in FILES.items()
    }
    at = NOW.isoformat()
    files["memories.json"]["memories"] = [
        {"content": "Likes tea\nwith milk", "created_at": at, "superseded_by": None},
        {"content": "Likes coffee", "created_at": at, "superseded_by": "x"},
    ]
    files["to-dos.json"]["to_dos"] = [{"title": "Call Sam", "status": "done", "due_at": at}]
    turns = [Turn(id="a", role="user", text="hé 🙂", at=at, channel="telegram")]
    data = pack(files, turns, tz="Asia/Kolkata", now=NOW)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert set(z.namelist()) == {"read-me-first.md", "chat.json", *FILES}
        text = z.read("read-me-first.md").decode()
        assert json.loads(z.read("chat.json"))["messages"][0]["text"] == "hé 🙂"
        assert len(json.loads(z.read("memories.json"))["memories"]) == 2
    assert "- Likes tea with milk (29 Dec 2026, 15:30)" in text
    assert "coffee" not in text  # an older version, in the JSON only
    assert "- [x] Call Sam (due 29 Dec 2026, 15:30)" in text
    assert "**You**, 29 Dec 2026, 15:30 (telegram)" in text
    assert file_name(NOW) == "budbyte-export-2026-12-29.zip"


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("delete my account", True),
        ('  Delete  my Account." ', True),
        ("please delete my account", False),
        ("delete my account tomorrow", False),
        ("", False),
    ],
)
def test_only_the_exact_phrase_counts(text: str, ok: bool) -> None:
    assert is_phrase(text) is ok


# --- deleting -------------------------------------------------------------------------------


@pytest.fixture
def rows(monkeypatch: pytest.MonkeyPatch) -> list[UUID]:
    """Stands in for the SQL. Holds the users whose rows were deleted."""
    gone: list[UUID] = []

    async def delete_rows(_db: Any, user_id: UUID) -> tuple[set[str], list[UUID]]:
        gone.append(user_id)
        return {str(user_id), str(TG_ID), "todo-1", str(PC_ID)}, [PC_ID]

    monkeypatch.setattr(account_delete, "_delete_rows", delete_rows)
    return gone


async def test_deleting_removes_the_chat_and_every_redis_key_of_the_user(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, rows: list[UUID]
) -> None:
    chat, me, other = _chat(fake_redis, keys), uuid4(), uuid4()
    await _say(chat, me, "my secret")
    await _say(chat, other, "hello")
    [reply] = [t["id"] for t in await chat.history(str(me)) if t["role"] == "buddy"]
    mine = [
        keys.user_credits("2026-12-29", str(me)),
        keys.nudge_sent("c", "todo-1", 5),
        keys.nudge_sent("k", str(me), 5),
        keys.todo_message(TG_ID, 9),
        keys.tg_reply(reply),
    ]
    theirs = [keys.user_credits("2026-12-29", str(other)), keys.nudge_sent("c", "todo-2", 5)]
    for key in mine + theirs:
        await fake_redis.set(key, "x")
    await fake_redis.zadd(keys.nudge_due(), {f"c:{me}:todo-1": 1, f"k:{me}": 1, f"k:{other}": 1})
    await delete_account(chat, _scope, cast(Any, fake_redis), keys, me)
    assert rows == [me]
    assert await chat.history(str(me)) == []
    assert len(await chat.history(str(other))) == 2
    assert [await fake_redis.exists(k) for k in mine] == [0] * len(mine)
    assert [await fake_redis.exists(k) for k in theirs] == [1] * len(theirs)
    assert await cast(Any, fake_redis).zrange(keys.nudge_due(), 0, -1) == [f"k:{other}"]


async def test_deleting_disconnects_the_users_pcs(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, rows: list[UUID]
) -> None:
    await presence.set_online(fake_redis, keys, PC_ID)
    async with cast(Any, fake_redis).pubsub() as line:
        await line.subscribe(keys.device_wake())
        await line.get_message(timeout=1)  # the acknowledgement
        await delete_account(_chat(fake_redis, keys), _scope, cast(Any, fake_redis), keys, uuid4())
        said = await line.get_message(timeout=1)
    assert said["data"] == str(PC_ID)
    assert await presence.online(fake_redis, keys, [PC_ID]) == set()


async def test_a_turn_that_waited_does_not_bring_the_chat_back(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, rows: list[UUID]
) -> None:
    chat, me = _chat(fake_redis, keys), uuid4()
    await delete_account(chat, _scope, cast(Any, fake_redis), keys, me)
    with pytest.raises(AccountDeleted):
        await _say(chat, me, "still there?")
    with pytest.raises(AccountDeleted):
        await chat.append_buddy_turn(str(me), turn_id="n", text="x", channel="web", at=NOW)
    assert await chat.history(str(me)) == []
    assert not await fake_redis.exists(keys.turn_lock(str(me)))


async def test_nothing_is_deleted_while_a_reply_is_written(
    fake_redis: fakeredis.FakeAsyncRedis,
    keys: RedisKeys,
    rows: list[UUID],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chat, me = _chat(fake_redis, keys), uuid4()
    await _say(chat, me, "hello")
    await fake_redis.set(keys.turn_lock(str(me)), "a reply")
    monkeypatch.setattr("budbyte_api.chat.service.HIDE_WAIT_S", 0.0)
    with pytest.raises(TurnBusy):
        await delete_account(chat, _scope, cast(Any, fake_redis), keys, me)
    assert rows == []
    assert len(await chat.history(str(me))) == 2


async def test_a_delete_counts_even_when_redis_is_down(
    fake_redis: fakeredis.FakeAsyncRedis,
    keys: RedisKeys,
    rows: list[UUID],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chat, me = _chat(fake_redis, keys), uuid4()
    real_set = fake_redis.set

    async def broken_set(name: Any, *args: Any, **kwargs: Any) -> Any:
        if name == keys.account_deleted(str(me)):
            raise RedisError("down")
        return await real_set(name, *args, **kwargs)

    monkeypatch.setattr(fake_redis, "set", broken_set)
    await delete_account(chat, _scope, cast(Any, fake_redis), keys, me)
    assert rows == [me]


async def test_a_failed_delete_can_be_tried_again(
    fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys, monkeypatch: pytest.MonkeyPatch
) -> None:
    chat, me = _chat(fake_redis, keys), uuid4()

    async def broken(_db: Any, _user: UUID) -> tuple[set[str], list[UUID]]:
        raise OSError("database went away")

    monkeypatch.setattr(account_delete, "_delete_rows", broken)
    with pytest.raises(OSError, match="went away"):
        await delete_account(chat, _scope, cast(Any, fake_redis), keys, me)
    await _say(chat, me, "I still have an account")  # not refused


# --- the web routes -------------------------------------------------------------------------


@pytest.fixture
async def web(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[httpx.AsyncClient, list[UUID], User]]:
    app = create_app(settings, redis=fake_redis)
    me = User(id=uuid4(), display_name="Ann", timezone="UTC", is_admin=False)
    deleted: list[UUID] = []
    commits: list[int] = []

    async def commit() -> None:
        commits.append(1)

    async def db() -> AsyncIterator[Any]:
        yield SimpleNamespace(commit=commit)

    async def delete(_chat: Any, _scope: Any, _redis: Any, _keys: Any, user_id: UUID) -> None:
        assert commits  # or the delete would wait for this request's own row lock
        deleted.append(user_id)

    async def export(_db: Any, _chat: Any, user: User, _now: datetime) -> bytes:
        return f"zip of {user.id}".encode()

    monkeypatch.setattr("budbyte_api.routes.account.delete_account", delete)
    monkeypatch.setattr("budbyte_api.routes.account.session_scope", lambda _e: _scope)  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    monkeypatch.setattr("budbyte_api.routes.account.build_export", export)
    app.dependency_overrides[current_user] = lambda: me
    app.dependency_overrides[get_db] = db
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, deleted, me


async def test_export_downloads_only_my_data_and_is_limited(
    web: tuple[httpx.AsyncClient, list[UUID], User],
) -> None:
    client, _, me = web
    r = await client.get("/me/export")
    assert (r.status_code, r.content) == (200, f"zip of {me.id}".encode())
    assert r.headers["content-type"] == "application/zip"
    assert r.headers["cache-control"] == "no-store"
    assert 'attachment; filename="budbyte-export-' in r.headers["content-disposition"]
    codes = [(await client.get("/me/export")).status_code for _ in range(5)]
    assert codes == [200] * 4 + [429]


async def test_delete_needs_the_phrase_and_signs_out(
    web: tuple[httpx.AsyncClient, list[UUID], User],
) -> None:
    client, deleted, me = web
    wrong = await client.post("/me/delete", json={"phrase": "yes"}, headers=ORIGIN)
    assert (wrong.status_code, deleted) == (422, [])
    r = await client.post("/me/delete", json={"phrase": "Delete my account"}, headers=ORIGIN)
    assert (r.status_code, deleted) == (204, [me.id])
    assert 'bb_session=""' in r.headers["set-cookie"]


async def test_another_website_cannot_delete(
    web: tuple[httpx.AsyncClient, list[UUID], User],
) -> None:
    client, deleted, _ = web
    r = await client.post(
        "/me/delete", json={"phrase": "delete my account"}, headers={"Origin": "https://evil.test"}
    )
    assert (r.status_code, deleted) == (403, [])


# --- Telegram -------------------------------------------------------------------------------


class Tg:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.files: list[tuple[int, str, bytes]] = []

    async def send_message(self, _chat: int, text: str, *, buttons: Any = None) -> None:
        self.sent.append(text)

    async def send_document(
        self, chat_id: int, name: str, data: bytes, *, caption: str | None = None
    ) -> None:
        self.files.append((chat_id, name, data))


class Bot:
    def __init__(self, redis: Any, keys: RedisKeys, settings: Settings) -> None:
        self.tg, self.redis, self.keys = Tg(), redis, keys
        self.user: User | None = User(id=uuid4(), display_name="Ann", timezone="UTC")
        self.deleted: list[UUID] = []
        self.busy = False
        self.ctx = CommandContext(
            tg=cast(Any, self.tg),
            redis=redis,
            keys=keys,
            settings=settings,
            session_scope=_scope,
            chat=cast(Any, object()),
        )

    async def says(self, text: str, **job: Any) -> str:
        """The answer, or "" when the message went on to the chat."""
        self.tg.sent.clear()
        base = {"type": "tg.message", "chat_id": TG_ID, "from_id": TG_ID, "text": text}
        await handle_job({**base, **job}, ctx=self.ctx, chat=None)
        [answer] = self.tg.sent or [""]
        return answer


@pytest.fixture
def bot(
    fake_redis: fakeredis.FakeAsyncRedis,
    keys: RedisKeys,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> Bot:
    b = Bot(fake_redis, keys, settings)

    async def by_telegram(_db: Any, tg_id: int) -> User | None:
        return b.user if tg_id == TG_ID else None

    async def delete(_chat: Any, _scope: Any, _redis: Any, _keys: Any, user_id: UUID) -> None:
        if b.busy:
            raise TurnBusy
        b.deleted.append(user_id)
        b.user = None

    async def export(_db: Any, _chat: Any, user: User, _now: datetime) -> bytes:
        return str(user.id).encode()

    monkeypatch.setattr(repo, "user_by_telegram", by_telegram)
    monkeypatch.setattr(account_commands, "delete_account", delete)
    monkeypatch.setattr(account_commands, "build_export", export)
    return b


async def test_export_command_sends_the_file(bot: Bot) -> None:
    assert bot.user is not None
    me = str(bot.user.id).encode()
    assert await bot.says("/export") == ""
    [(chat_id, name, data)] = bot.tg.files
    assert (chat_id, data) == (TG_ID, me)
    assert name.endswith(".zip")
    for _ in range(4):
        await bot.says("/export")
    assert await bot.says("/export") == account_commands.TOO_MANY
    assert len(bot.tg.files) == 5


async def test_a_file_telegram_does_not_take_is_said_not_retried(bot: Bot) -> None:
    async def refuse(*_a: Any, **_kw: Any) -> None:
        raise httpx.ReadTimeout("slow")

    bot.tg.send_document = refuse
    assert await bot.says("/export") == account_commands.NOT_SENT


async def test_deleting_takes_the_command_and_then_the_phrase(bot: Bot) -> None:
    assert bot.user is not None
    me = bot.user.id
    assert await bot.says("delete my account") == account_commands.ASK_FIRST
    assert await bot.says("/deleteaccount") == account_commands.ASK_DELETE
    assert bot.deleted == []
    assert await bot.says("Delete my account") == account_commands.DELETED
    assert bot.deleted == [me]
    # Again, as when the first answer got lost: it must not say that nothing was deleted.
    assert await bot.says("delete my account") == account_commands.NO_ACCOUNT


async def test_the_question_expires_and_forwarded_words_do_not_count(bot: Bot) -> None:
    await bot.says("/deleteaccount")
    ttl = await bot.redis.ttl(bot.keys.account_delete_asked(TG_ID))
    assert 0 < ttl <= 300
    await bot.says("delete my account", forwarded=True)
    assert bot.deleted == []


async def test_deleting_during_a_reply_can_be_repeated(bot: Bot) -> None:
    await bot.says("/deleteaccount")
    bot.busy = True
    assert await bot.says("delete my account") == account_commands.BUSY
    bot.busy = False
    assert await bot.says("delete my account") == account_commands.DELETED


async def test_somebody_without_an_account(bot: Bot) -> None:
    bot.user = None
    assert await bot.says("/export") == account_commands.NO_ACCOUNT
    assert await bot.says("/deleteaccount") == account_commands.NO_ACCOUNT


async def test_waiting_jobs_of_a_deleted_user_do_nothing(bot: Bot) -> None:
    user = str(uuid4())
    await bot.redis.set(bot.keys.account_deleted(user), "1")
    job = {"type": "memory.ingest", "user_id": user}  # would fail: it has no text
    await handle_job(job, ctx=bot.ctx, chat=cast(Any, SimpleNamespace(memory=object())))


async def test_send_document_uploads_the_file() -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

    tg = TelegramClient("t")
    tg._http = httpx.AsyncClient(  # pyright: ignore[reportPrivateUsage]
        transport=httpx.MockTransport(answer), base_url="https://api.telegram.org/bott"
    )
    assert await tg.send_document(5, "a.zip", b"PK123", caption="hi") == {"message_id": 1}
    body = seen[0].content
    assert seen[0].url.path == "/bott/sendDocument"
    assert b'filename="a.zip"' in body
    assert b"PK123" in body
    await tg.aclose()
