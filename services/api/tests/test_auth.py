"""Auth API (ticket 06): deep-link login, linking, sessions, origin check, rate limits."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import fakeredis
import httpx
import pytest
from asgi_lifespan import LifespanManager
from fastapi import FastAPI, Response
from pydantic import SecretStr
from structlog.testing import capture_logs

from budbyte_api import repo
from budbyte_api.auth import codes, sessions
from budbyte_api.commitments.types import NudgeEntry
from budbyte_api.deps import get_db
from budbyte_api.main import create_app
from budbyte_api.models import Identity, User
from budbyte_api.models import Session as SessionRow
from budbyte_api.nudges.prefs import NudgePrefs
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.telegram.commands import CommandContext, handle_callback, handle_command

from .conftest import HEADER_SECRET, PATH_SECRET, stored_keys, tg_update

WEB = "https://app.example.test"
ADMIN_TG = 777


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={
            "session_secret": SecretStr("s" * 40),
            "telegram_bot_username": "BudByteBot",
            "admin_telegram_id": ADMIN_TG,
            "web_origin": WEB,
        }
    )


@dataclass
class FakeDb:
    users: dict[UUID, User] = field(default_factory=dict[UUID, User])
    identities: list[Identity] = field(default_factory=list[Identity])
    sessions: dict[str, SessionRow] = field(default_factory=dict[str, SessionRow])
    touched: list[str] = field(default_factory=list[str])
    moves: list[Any] = field(default_factory=list[Any])
    zone_at_lock: str | None = None  # what another tab saved meanwhile

    def install(self, mp: pytest.MonkeyPatch) -> None:
        async def get_or_create(
            _db: Any, *, tg_id: int, username: str | None, first_name: str | None, is_admin: bool
        ) -> User:
            for i in self.identities:
                if i.kind == "telegram" and i.subject == str(tg_id):
                    return self.users[i.user_id]
            user = User(
                id=uuid4(),
                display_name=repo.telegram_display_name(first_name, username, tg_id),
                timezone="UTC",
                is_admin=is_admin,
            )
            self.users[user.id] = user
            self.identities.append(
                Identity(
                    id=uuid4(),
                    user_id=user.id,
                    kind="telegram",
                    subject=str(tg_id),
                    username=username,
                )
            )
            return user

        async def link(
            _db: Any, *, user_id: UUID, kind: str, subject: str, username: str | None
        ) -> Identity:
            for i in self.identities:
                if i.kind == kind and i.subject == subject:
                    if i.user_id != user_id:
                        raise repo.IdentityConflict("taken")
                    return i
            ident = Identity(
                id=uuid4(), user_id=user_id, kind=kind, subject=subject, username=username
            )
            self.identities.append(ident)
            return ident

        async def create_session(
            _db: Any, *, user_id: UUID, token_hash: str, expires_at: Any, **_kw: Any
        ) -> SessionRow:
            row = SessionRow(
                id=uuid4(),
                user_id=user_id,
                token_hash=token_hash,
                expires_at=expires_at,
                last_seen_at=sessions.utcnow(),
                revoked_at=None,
            )
            self.sessions[token_hash] = row
            return row

        async def get_active(_db: Any, token_hash: str, now: Any) -> tuple[SessionRow, User] | None:
            row = self.sessions.get(token_hash)
            if row is None or row.revoked_at is not None or row.expires_at <= now:
                return None
            return row, self.users[row.user_id]

        async def touch(_db: Any, token_hash: str, now: Any) -> None:
            self.touched.append(token_hash)
            self.sessions[token_hash].last_seen_at = now

        async def revoke(_db: Any, token_hash: str) -> None:
            row = self.sessions.get(token_hash)
            if row is not None:
                row.revoked_at = sessions.utcnow()

        async def list_identities(_db: Any, user_id: UUID) -> list[Identity]:
            return [i for i in self.identities if i.user_id == user_id]

        async def get_user(_db: Any, user_id: UUID) -> User | None:
            return self.users.get(user_id)

        async def set_timezone(_db: Any, *, user_id: UUID, timezone: str) -> None:
            self.users[user_id].timezone = timezone
            self.users[user_id].timezone_confirmed = True

        async def lock_timezone(_db: Any, user_id: UUID) -> str:
            return self.zone_at_lock or self.users[user_id].timezone

        async def rebase(_db: Any, _uid: UUID, *, old_tz: str, new_tz: str, **_kw: Any) -> None:
            self.moves.append((old_tz, new_tz))

        async def reschedule(_db: Any, _uid: UUID, *, tz: str, **_kw: Any) -> None:
            self.moves.append(tz)

        mp.setattr("budbyte_api.commitments.store.rebase_dates", rebase)
        mp.setattr("budbyte_api.nudges.prefs.reschedule_checkin", reschedule)

        async def load(_db: Any, _uid: UUID) -> NudgePrefs:
            return NudgePrefs()

        async def release_held(_db: Any, _uid: UUID, **_kw: Any) -> list[NudgeEntry]:
            return []

        mp.setattr("budbyte_api.nudges.prefs.load", load)
        mp.setattr("budbyte_api.commitments.store.release_held", release_held)

        for name, fn in {
            "set_timezone": set_timezone,
            "lock_timezone": lock_timezone,
            "get_or_create_telegram_user": get_or_create,
            "link_identity": link,
            "create_session": create_session,
            "get_active_session": get_active,
            "touch_session": touch,
            "revoke_session": revoke,
            "list_identities": list_identities,
            "get_user": get_user,
        }.items():
            mp.setattr(repo, name, fn)


class FakeTg:
    def __init__(self) -> None:
        self.sent: list[tuple[int, str]] = []
        self.keyboards: list[list[list[tuple[str, str]]]] = []
        self.answered: list[str] = []

    async def send_message(
        self, chat_id: int, text: str, *, buttons: list[list[tuple[str, str]]] | None = None
    ) -> None:
        self.sent.append((chat_id, text))
        if buttons is not None:
            self.keyboards.append(buttons)

    async def edit_message_text(self, chat_id: int, message_id: int, text: str) -> None:
        self.sent.append((chat_id, text))

    async def answer_callback_query(self, callback_id: str) -> None:
        self.answered.append(callback_id)


class _Scope:
    async def __aenter__(self) -> object:
        return object()

    async def __aexit__(self, *_a: object) -> None:
        return None


@dataclass
class Env:
    client: httpx.AsyncClient
    app: FastAPI
    redis: fakeredis.FakeAsyncRedis
    keys: RedisKeys
    settings: Settings
    db: FakeDb
    tg: FakeTg
    ctx: CommandContext
    numbers: dict[str, str] = field(default_factory=dict[str, str])

    async def press(self, data: str, *, from_id: int = 42, username: str | None = "ann") -> None:
        job = {
            "type": "tg.callback",
            "chat_id": from_id,
            "from_id": from_id,
            "username": username,
            "first_name": "Ann",
            "callback_id": "cb1",
            "message_id": 7,
            "data": data,
        }
        await handle_callback(self.ctx, job)

    def button(self, label: str) -> str:
        return next(data for row in self.tg.keyboards[-1] for text, data in row if text == label)

    async def confirm(self, code: str, *, from_id: int = 42, username: str | None = "ann") -> None:
        """Open the link in Telegram and tap the number the web page shows."""
        await self.bot(f"/start login_{code}", from_id=from_id, username=username)
        await self.press(self.button(self.numbers[code]), from_id=from_id, username=username)

    async def status(self, code: str, client: httpx.AsyncClient | None = None) -> httpx.Response:
        return await (client or self.client).post("/auth/telegram/status", json={"code": code})

    async def start(self, **body: Any) -> str:
        r = await self.client.post("/auth/telegram/start", json=body)
        assert r.status_code == 200, r.text
        code = str(r.json()["code"])
        self.numbers[code] = str(r.json()["match_number"])
        return code

    async def bot(
        self, text: str, *, from_id: int = 42, username: str | None = "ann", first: str = "Ann"
    ) -> None:
        job = {
            "type": "tg.message",
            "chat_id": from_id,
            "text": text,
            "from_id": from_id,
            "username": username,
            "first_name": first,
        }
        assert await handle_command(self.ctx, job)

    async def start_login(self) -> str:
        return await self.start()

    async def sign_in(self, from_id: int = 42) -> str:
        code = await self.start_login()
        await self.confirm(code, from_id=from_id)
        r = await self.status(code)
        assert r.json()["status"] == "done"
        return code


@pytest.fixture
async def env(
    settings: Settings, fake_redis: fakeredis.FakeAsyncRedis, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Env]:
    db = FakeDb()
    db.install(monkeypatch)
    app = create_app(settings, redis=fake_redis)

    async def fake_get_db() -> AsyncIterator[object]:
        yield object()

    app.dependency_overrides[get_db] = fake_get_db
    keys = RedisKeys(settings.redis_key_prefix)
    tg = FakeTg()
    ctx = CommandContext(
        tg=tg,  # type: ignore[arg-type]
        redis=fake_redis,
        keys=keys,
        settings=settings,
        session_scope=lambda: _Scope(),  # type: ignore[arg-type,return-value]
    )
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test", headers={"Origin": WEB}
        ) as c:
            yield Env(c, app, fake_redis, keys, settings, db, tg, ctx)


# --- login flow ---------------------------------------------------------------------------


async def test_full_login_flow(env: Env) -> None:
    r = await env.client.post("/auth/telegram/start", json={})
    body = r.json()
    assert r.status_code == 200
    assert body["deep_link"] == f"https://telegram.me/BudByteBot?start=login_{body['code']}"
    assert body["expires_at"]
    code = body["code"]
    env.numbers[code] = body["match_number"]
    assert "bb_login_flow=" in r.headers["set-cookie"]
    assert "HttpOnly" in r.headers["set-cookie"]

    pending = await env.status(code)
    assert pending.json() == {"status": "pending", "user": None}
    assert "set-cookie" not in pending.headers

    await env.confirm(code)
    assert env.tg.sent[-1][1].startswith("Signed in on the web")
    assert env.tg.answered == ["cb1"]

    done = await env.status(code)
    assert done.status_code == 200
    assert done.json()["status"] == "done"
    assert done.json()["user"]["display_name"] == "Ann"
    cookie = done.headers["set-cookie"]
    assert cookie.startswith("bb_session=")
    for flag in ("HttpOnly", "Path=/", "SameSite=lax", f"Max-Age={30 * 86400}"):
        assert flag in cookie
    assert "Secure" not in cookie  # test environment

    me = await env.client.get("/me")
    assert me.status_code == 200
    assert me.json()["identities"] == [{"kind": "telegram", "username": "ann"}]
    assert me.json()["is_admin"] is False
    assert me.json()["timezone"] == "UTC"


async def test_session_token_is_stored_hashed(env: Env) -> None:
    await env.sign_in()
    token = env.client.cookies["bb_session"]
    assert token not in env.db.sessions
    assert sessions.hash_token(env.settings, token) in env.db.sessions


async def test_code_is_single_use(env: Env) -> None:
    code = await env.sign_in()
    again = await env.status(code)
    assert again.json()["status"] == "expired"
    assert await stored_keys(env.redis, "*auth:login:*") == []


async def test_code_is_stored_hashed_with_ttl(env: Env) -> None:
    code = await env.start_login()
    found = await stored_keys(env.redis, "*auth:login:*")
    assert len(found) == 1
    assert code not in found[0]
    assert found[0] == env.keys.login_code(codes.hash_code(code))
    assert 0 < await env.redis.ttl(found[0]) <= env.settings.login_code_ttl_seconds


async def test_expired_code(env: Env) -> None:
    code = await env.start_login()
    await env.redis.delete(env.keys.login_code(codes.hash_code(code)))
    await env.bot(f"/start login_{code}")
    assert env.tg.sent[-1][1] == "That sign-in link expired. Tap the button on the web again."
    r = await env.status(code)
    assert r.json()["status"] == "expired"
    assert env.db.users == {}


async def test_unknown_code_status_is_expired(env: Env) -> None:
    r = await env.status("nope")
    assert r.json()["status"] == "expired"


async def test_admin_flag_from_admin_telegram_id(env: Env) -> None:
    await env.sign_in(from_id=ADMIN_TG)
    assert (await env.client.get("/me")).json()["is_admin"] is True


async def test_start_503_when_bot_username_unset(env: Env) -> None:
    env.app.state.settings = env.settings.model_copy(update={"telegram_bot_username": None})
    r = await env.client.post("/auth/telegram/start", json={})
    assert r.status_code == 503


async def test_start_without_body_is_a_login_start(env: Env) -> None:
    r = await env.client.post("/auth/telegram/start")
    assert r.status_code == 200


# --- link flow ----------------------------------------------------------------------------


async def test_link_requires_a_session(env: Env) -> None:
    r = await env.client.post("/auth/telegram/start", json={"link": True})
    assert r.status_code == 401


async def test_link_flow_adds_identity_without_new_session(env: Env) -> None:
    await env.sign_in(from_id=42)
    session_count = len(env.db.sessions)
    code = await env.start(link=True)
    state = await codes.lookup(env.redis, env.keys, code)
    assert state is not None
    assert state.get("mode") == "link"

    # A different Telegram account sends the code (simulates linking a second identity).
    await env.bot(f"/start login_{code}", from_id=99, username="ann2")
    assert "Ann" in env.tg.sent[-1][1]  # names the account this Telegram would join
    assert {i.subject for i in env.db.identities} == {"42"}  # nothing until the number is tapped
    await env.press(env.button(env.numbers[code]), from_id=99, username="ann2")
    assert env.tg.sent[-1][1].startswith("Linked")
    done = await env.status(code)
    assert done.json() == {"status": "done", "user": None}
    assert len(env.db.sessions) == session_count
    subjects = {i.subject for i in env.db.identities}
    assert subjects == {"42", "99"}
    assert len((await env.client.get("/me")).json()["identities"]) == 2


async def test_link_conflict(env: Env) -> None:
    await env.sign_in(from_id=42)
    other = await env.start()
    # Telegram account 55 already belongs to another BudByte user.
    await env.confirm(other, from_id=55)
    code = await env.start(link=True)
    await env.confirm(code, from_id=55)
    assert "already belongs" in env.tg.sent[-1][1]
    status = await env.status(code)
    assert status.json()["status"] == "conflict"
    assert {i.subject for i in env.db.identities} == {"42", "55"}


# --- sessions -----------------------------------------------------------------------------


async def test_patch_me_saves_the_browser_time_zone(env: Env) -> None:
    await env.sign_in()
    r = await env.client.patch("/me", json={"timezone": "Asia/Dubai"})
    assert r.status_code == 200, r.text
    assert r.json()["timezone"] == "Asia/Dubai"
    assert (await env.client.get("/me")).json()["timezone"] == "Asia/Dubai"
    assert env.db.moves == [("UTC", "Asia/Dubai"), "Asia/Dubai"]


async def test_two_tabs_saving_the_same_zone_move_dates_once(env: Env) -> None:
    await env.sign_in()
    env.db.zone_at_lock = "Asia/Kolkata"  # the other tab won the lock first
    r = await env.client.patch("/me", json={"timezone": "Asia/Kolkata"})
    assert r.status_code == 200
    assert env.db.moves == []


async def test_a_user_really_on_utc_can_confirm_it(env: Env) -> None:
    await env.sign_in()
    assert (await env.client.get("/me")).json()["timezone_confirmed"] is False
    r = await env.client.patch("/me", json={"timezone": "UTC"})
    assert r.json()["timezone_confirmed"] is True
    assert (await env.client.get("/me")).json()["timezone_confirmed"] is True
    assert env.db.moves == []  # same zone: no to-do or check-in moves


@pytest.mark.parametrize("bad", ["Mars/Base", "", "../etc/passwd", "Europe", "x" * 200])
async def test_patch_me_rejects_unknown_time_zones(env: Env, bad: str) -> None:
    await env.sign_in()
    assert (await env.client.patch("/me", json={"timezone": bad})).status_code == 422
    assert (await env.client.get("/me")).json()["timezone"] == "UTC"


async def test_patch_me_needs_a_session_and_the_web_origin(env: Env) -> None:
    body = {"timezone": "Asia/Dubai"}
    assert (await env.client.patch("/me", json=body)).status_code == 401
    await env.sign_in()
    r = await env.client.patch("/me", json=body, headers={"Origin": "https://evil.test"})
    assert r.status_code == 403


async def test_me_requires_session(env: Env) -> None:
    assert (await env.client.get("/me")).status_code == 401


async def test_logout_revokes_and_clears_cookie(env: Env) -> None:
    await env.sign_in()
    r = await env.client.post("/auth/logout")
    assert r.status_code == 204
    assert 'bb_session=""' in r.headers["set-cookie"] or "bb_session=;" in r.headers["set-cookie"]
    assert all(row.revoked_at is not None for row in env.db.sessions.values())
    # Even a client that kept the old token is rejected.
    env.client.cookies.set("bb_session", "stale")
    assert (await env.client.get("/me")).status_code == 401


async def test_revoked_token_replay_is_401(env: Env) -> None:
    await env.sign_in()
    token = env.client.cookies["bb_session"]
    await env.client.post("/auth/logout")
    env.client.cookies.set("bb_session", token)
    assert (await env.client.get("/me")).status_code == 401


async def test_last_seen_is_touched_at_most_every_five_minutes(env: Env) -> None:
    await env.sign_in()
    await env.client.get("/me")
    assert env.db.touched == []  # just created
    row = next(iter(env.db.sessions.values()))
    row.last_seen_at = sessions.utcnow() - timedelta(minutes=6)
    await env.client.get("/me")
    await env.client.get("/me")
    assert len(env.db.touched) == 1


async def test_missing_session_secret_fails_clearly(settings: Settings) -> None:
    with pytest.raises(RuntimeError, match="SESSION_SECRET"):
        sessions.hash_token(settings.model_copy(update={"session_secret": None}), "x")


@pytest.mark.parametrize(
    ("environment", "secure"),
    [("development", False), ("test", False), ("staging", True), ("production", True)],
)
def test_cookie_secure_flag_per_environment(
    settings: Settings, environment: str, secure: bool
) -> None:
    s = settings.model_copy(update={"environment": environment})
    resp = Response()
    sessions.set_cookie(resp, s, "tok")
    header = resp.headers["set-cookie"]
    assert ("Secure" in header) is secure
    assert "HttpOnly" in header
    assert "samesite=lax" in header.lower()
    cleared = Response()
    sessions.clear_cookie(cleared, s)
    assert ("Secure" in cleared.headers["set-cookie"]) is secure


# --- origin middleware --------------------------------------------------------------------


async def test_origin_mismatch_with_cookie_is_403(env: Env) -> None:
    await env.sign_in()
    r = await env.client.post("/auth/logout", headers={"Origin": "https://evil.test"})
    assert r.status_code == 403
    assert all(row.revoked_at is None for row in env.db.sessions.values())


async def test_missing_origin_with_cookie_is_403(env: Env) -> None:
    await env.sign_in()
    env.client.headers.pop("Origin")
    assert (await env.client.post("/auth/logout")).status_code == 403


async def test_wrong_origin_without_cookie_is_403(env: Env) -> None:
    r = await env.client.post(
        "/auth/telegram/start", json={}, headers={"Origin": "https://evil.test"}
    )
    assert r.status_code == 403


async def test_missing_origin_without_cookie_is_allowed(env: Env) -> None:
    env.client.headers.pop("Origin")
    assert (await env.client.post("/auth/telegram/start", json={})).status_code == 200


async def test_safe_methods_are_not_checked(env: Env) -> None:
    await env.sign_in()
    r = await env.client.get("/me", headers={"Origin": "https://evil.test"})
    assert r.status_code == 200


async def test_webhook_is_exempt_from_origin_check(env: Env) -> None:
    env.client.cookies.set("bb_session", "whatever")
    r = await env.client.post(
        f"/tg/webhook/{PATH_SECRET}",
        json=tg_update(),
        headers={"X-Telegram-Bot-Api-Secret-Token": HEADER_SECRET, "Origin": "https://evil.test"},
    )
    assert r.status_code == 200


# --- rate limits --------------------------------------------------------------------------


async def test_start_rate_limit(env: Env) -> None:
    from budbyte_api.routes.auth import START_LIMIT

    for _ in range(START_LIMIT):
        assert (await env.client.post("/auth/telegram/start", json={})).status_code == 200
    assert (await env.client.post("/auth/telegram/start", json={})).status_code == 429
    assert len(await stored_keys(env.redis, "*rl:auth:start:*")) == 1
    key = (await stored_keys(env.redis, "*rl:auth:start:*"))[0]
    assert key.startswith(env.settings.redis_key_prefix)
    assert 0 < await env.redis.ttl(key) <= 600


async def test_status_rate_limit(env: Env) -> None:
    from budbyte_api.routes.auth import STATUS_LIMIT

    for _ in range(STATUS_LIMIT):
        r = await env.status("x")
        assert r.status_code == 200
    r = await env.status("x")
    assert r.status_code == 429


async def test_forwarded_for_only_honoured_when_prod_like(env: Env) -> None:
    for _ in range(3):
        await env.client.post(
            "/auth/telegram/start", json={}, headers={"X-Forwarded-For": "1.2.3.4, 9.9.9.9"}
        )
    assert not [k for k in await stored_keys(env.redis, "*rl:auth:start:*") if "1.2.3.4" in k]
    env.app.state.settings = env.settings.model_copy(update={"environment": "staging"})
    await env.client.post(
        "/auth/telegram/start", json={}, headers={"X-Forwarded-For": "1.2.3.4, 9.9.9.9"}
    )
    assert any("1.2.3.4" in k for k in await stored_keys(env.redis, "*rl:auth:start:*"))


# --- logs ---------------------------------------------------------------------------------


async def test_codes_and_tokens_never_logged(env: Env, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    with capture_logs() as events:
        code = await env.sign_in()
        token = env.client.cookies["bb_session"]
        await env.client.get("/me")
        await env.client.post("/auth/logout")
        await env.status(code)
    blob = repr(events) + caplog.text
    assert code not in blob
    assert token not in blob


# --- webhook payload + plain commands -------------------------------------------------------


async def test_webhook_job_carries_sender_fields(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    update = tg_update(update_id=501, text="/start login_abc")
    update["message"]["from"] = {"id": 4242, "is_bot": False, "first_name": "Zed", "username": "zz"}
    update["message"]["chat"] = {"id": 4242, "type": "private"}
    r = await env.client.post(
        f"/tg/webhook/{PATH_SECRET}",
        json=update,
        headers={"X-Telegram-Bot-Api-Secret-Token": HEADER_SECRET},
    )
    assert r.status_code == 200
    import json

    [lane] = await stored_keys(env.redis, "*queue:interactive")
    raw: list[str] = await env.redis.lrange(lane, 0, -1)  # type: ignore[misc]
    job = json.loads(raw[0])
    assert (job["from_id"], job["username"], job["first_name"]) == (4242, "zz", "Zed")
    assert job["text"] == "/start login_abc"


async def test_plain_start_replies_welcome(env: Env) -> None:
    await env.bot("/start")
    assert "BudByte" in env.tg.sent[-1][1]
    assert env.db.users == {}


async def test_start_with_bot_suffix_and_unknown_command(env: Env) -> None:
    await env.bot("/start@BudByteBot")
    assert "BudByte" in env.tg.sent[-1][1]
    assert not await handle_command(env.ctx, {"chat_id": 1, "text": "/nope"})
    assert not await handle_command(env.ctx, {"chat_id": 1, "text": "hello"})


async def test_ping_still_pongs_with_db_time(env: Env) -> None:
    from datetime import UTC, datetime

    async def now() -> datetime:
        return datetime(2026, 11, 15, 12, 0, tzinfo=UTC)

    ctx = CommandContext(
        tg=env.tg,  # type: ignore[arg-type]
        redis=env.redis,
        keys=env.keys,
        settings=env.settings,
        db_now=now,
    )
    assert await handle_command(ctx, {"chat_id": 5, "text": "/ping"})
    assert "pong" in env.tg.sent[-1][1]
    assert "2026-11-15T12:00:00" in env.tg.sent[-1][1]


async def test_login_without_a_database_replies_friendly(env: Env) -> None:
    code = await env.start_login()
    ctx = CommandContext(
        tg=env.tg,  # type: ignore[arg-type]
        redis=env.redis,
        keys=env.keys,
        settings=env.settings,
        session_scope=None,
    )
    assert await handle_command(ctx, {"chat_id": 5, "text": f"/start login_{code}"})
    assert "database" in env.tg.sent[-1][1]
    state = await codes.lookup(env.redis, env.keys, code)
    assert state is not None
    assert state.get("status") == "pending"


async def test_worker_runs_commands_before_the_chat_reply(env: Env) -> None:
    from budbyte_api.worker import handle_job

    code = await env.start_login()
    await handle_job(
        {"type": "tg.message", "chat_id": 42, "from_id": 42, "text": f"/start login_{code}"},
        ctx=env.ctx,
    )
    assert len(env.tg.sent) == 1  # the question, and no chat reply
    await handle_job(
        {
            "type": "tg.callback",
            "chat_id": 42,
            "from_id": 42,
            "callback_id": "c",
            "message_id": 1,
            "data": env.button(env.numbers[code]),
        },
        ctx=env.ctx,
    )
    assert env.tg.sent[-1][1].startswith("Signed in on the web")


# --- confirming the request (a forwarded link must not sign anyone in) ----------------------


async def test_opening_the_link_only_asks_which_number(env: Env) -> None:
    code = await env.start()
    await env.bot(f"/start login_{code}")
    assert "only if you started this yourself" in env.tg.sent[-1][1]
    labels = [text for row in env.tg.keyboards[-1] for text, _ in row]
    numbers = labels[:3]
    assert env.numbers[code] in numbers
    assert len(set(numbers)) == 3
    assert all(len(n) == 2 and n.isdigit() for n in numbers)
    assert labels[3:] == ["Cancel"]
    assert all(len(d.encode()) <= 64 for row in env.tg.keyboards[-1] for _, d in row)
    assert (await env.status(code)).json()["status"] == "pending"
    assert env.db.users == {}


@pytest.mark.parametrize("pick", ["wrong", "Cancel"])
async def test_a_wrong_number_or_cancel_ends_the_request(env: Env, pick: str) -> None:
    code = await env.start()
    await env.bot(f"/start login_{code}")
    right = env.button(env.numbers[code])
    if pick == "wrong":
        labels = [text for text, _ in env.tg.keyboards[-1][0]]
        pick = next(n for n in labels if n != env.numbers[code])
    await env.press(env.button(pick))
    assert "didn't sign anyone in" in env.tg.sent[-1][1]
    await env.press(right)  # one try only
    r = await env.status(code)
    assert r.json()["status"] == "denied"
    assert env.db.users == {}
    assert env.db.sessions == {}


@pytest.mark.parametrize("data", ["", "nonsense", "login:", "login:abc", "login:nope:12"])
async def test_unknown_button_data_changes_nothing(env: Env, data: str) -> None:
    await env.press(data)
    assert env.tg.answered == ["cb1"]
    assert env.db.users == {}


async def test_only_the_browser_that_asked_can_collect_the_session(env: Env) -> None:
    code = await env.start()
    await env.confirm(code)
    transport = httpx.ASGITransport(app=env.app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers={"Origin": WEB}
    ) as other:
        r = await env.status(code, other)
        assert r.json()["status"] == "expired"
        assert "set-cookie" not in r.headers
    assert (await env.status(code)).json()["status"] == "done"  # the code was not consumed


async def test_one_browser_can_have_two_requests_open(env: Env) -> None:
    first = await env.start()
    second = await env.start()
    await env.confirm(first)
    assert (await env.status(first)).json()["status"] == "done"
    assert (await env.status(second)).json()["status"] == "pending"


async def test_the_status_check_cannot_be_a_plain_link(env: Env) -> None:
    code = await env.start()
    await env.confirm(code)
    r = await env.client.get("/auth/telegram/status", params={"code": code})
    assert r.status_code == 405
    assert (await env.status(code)).json()["status"] == "done"


async def test_webhook_queues_button_presses_from_private_chats_only(env: Env) -> None:
    import json

    def press(update_id: int, kind: str) -> dict[str, Any]:
        return {
            "update_id": update_id,
            "callback_query": {
                "id": "q1",
                "from": {"id": 42, "is_bot": False, "first_name": "Ann"},
                "message": {"message_id": 7, "chat": {"id": 42, "type": kind}},
                "data": "login:abc:12",
            },
        }

    headers = {"X-Telegram-Bot-Api-Secret-Token": HEADER_SECRET}
    for update in (press(601, "group"), press(602, "private")):
        r = await env.client.post(f"/tg/webhook/{PATH_SECRET}", json=update, headers=headers)
        assert r.status_code == 200
    [lane] = await stored_keys(env.redis, "*queue:interactive")
    raw: list[str] = await env.redis.lrange(lane, 0, -1)  # type: ignore[misc]
    [job] = [json.loads(item) for item in raw]
    assert (job["type"], job["data"], job["from_id"]) == ("tg.callback", "login:abc:12", 42)
    assert (job["callback_id"], job["message_id"], job["chat_id"]) == ("q1", 7, 42)


async def test_webhook_carries_the_pressed_message_text_and_buttons(env: Env) -> None:
    import json

    markup = {
        "inline_keyboard": [
            [{"text": "Forget: a", "callback_data": "mem:f:1"}],
            [{"text": "Open", "url": "https://example.test"}],
            [{"text": "Keep everything", "callback_data": "mem:k"}],
        ]
    }
    update = {
        "update_id": 701,
        "callback_query": {
            "id": "q1",
            "from": {"id": 42, "is_bot": False, "first_name": "Ann"},
            "message": {
                "message_id": 7,
                "chat": {"id": 42, "type": "private"},
                "text": "Got it.",
                "reply_markup": markup,
            },
            "data": "mem:f:1",
        },
    }
    headers = {"X-Telegram-Bot-Api-Secret-Token": HEADER_SECRET}
    r = await env.client.post(f"/tg/webhook/{PATH_SECRET}", json=update, headers=headers)
    assert r.status_code == 200
    [lane] = await stored_keys(env.redis, "*queue:interactive")
    raw: list[str] = await env.redis.lrange(lane, 0, -1)  # type: ignore[misc]
    [job] = [json.loads(item) for item in raw]
    assert job["message_text"] == "Got it."
    assert job["message_buttons"] == [[["Forget: a", "mem:f:1"]], [["Keep everything", "mem:k"]]]
