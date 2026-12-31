"""PC and approval routes: who may call them and what they answer."""

from __future__ import annotations

from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import fakeredis
import httpx
import pytest
from asgi_lifespan import LifespanManager
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.testclient import TestClient
from pydantic import SecretStr

from budbyte_api.auth.deps import current_user
from budbyte_api.deps import get_db
from budbyte_api.desktop import presence, service
from budbyte_api.desktop.service import DesktopService
from budbyte_api.main import create_app
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.routes import devices
from budbyte_api.settings import Settings
from budbyte_protocol.actions import Lock, OpenApp
from budbyte_protocol.signing import (
    pair_text,
    private_key_to_text,
    public_key_to_text,
    sign_text,
)
from tests.desktop_fakes import NOW, FakeStore

USER: Any = SimpleNamespace(id=uuid4(), is_admin=True, display_name="Sam")
SERVER = Ed25519PrivateKey.generate()
PC = Ed25519PrivateKey.generate()
START = {"name": "Desk PC", "public_key": public_key_to_text(PC.public_key())}


@asynccontextmanager
async def _client(
    settings: Settings, redis: Any, fake: FakeStore, user: Any = USER
) -> AsyncGenerator[httpx.AsyncClient]:
    app: FastAPI = create_app(settings, redis=redis)

    async def no_db() -> AsyncIterator[object]:
        yield object()

    keys = RedisKeys(settings.redis_key_prefix)
    if user is not None:
        app.dependency_overrides[current_user] = lambda: user
    app.dependency_overrides[get_db] = no_db
    app.dependency_overrides[devices.desktop_service] = lambda: DesktopService(
        fake.scope, redis, keys, settings.desktop_access, lambda: NOW
    )
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeStore:
    fake = FakeStore()
    monkeypatch.setattr(service, "store", fake)
    monkeypatch.setattr(devices, "store", fake)
    monkeypatch.setattr(service.activity, "add", fake.add_activity)
    return fake


@pytest.fixture
def on(settings: Settings) -> Settings:
    return settings.model_copy(
        update={"device_signing_key": SecretStr(private_key_to_text(SERVER))}
    )


@pytest.fixture
async def web(
    on: Settings, fake_redis: fakeredis.FakeAsyncRedis, fake: FakeStore
) -> AsyncIterator[httpx.AsyncClient]:
    async with _client(on, fake_redis, fake) as c:
        yield c


def _status(code: str, signer: Ed25519PrivateKey = PC) -> dict[str, str]:
    return {"code": code, "signature": sign_text(signer, pair_text(code))}


async def test_pairing_from_start_to_finish(web: httpx.AsyncClient, fake: FakeStore) -> None:
    started = (await web.post("/device/pair/start", json=START)).json()
    code, number = started["code"], started["number"]
    assert (await web.post("/device/pair/status", json=_status(code))).json()["status"] == "pending"
    claim = (await web.post("/devices/pair", json={"code": code})).json()
    assert claim["name"] == "Desk PC"
    assert number in claim["options"]
    paired = await web.post("/devices/pair/confirm", json={"code": code, "number": number})
    assert paired.status_code == 200
    done = (await web.post("/device/pair/status", json=_status(code))).json()
    assert done == {
        "status": "done",
        "device_id": paired.json()["id"],
        "server_key": public_key_to_text(SERVER.public_key()),
        "owner": "Sam",
    }
    (listed,) = (await web.get("/devices")).json()
    assert (listed["name"], listed["status"]) == ("Desk PC", "offline")
    stranger = _status(code, Ed25519PrivateKey.generate())
    assert (await web.post("/device/pair/status", json=stranger)).json()["status"] == "expired"


async def test_a_wrong_code_or_number_is_refused(web: httpx.AsyncClient, fake: FakeStore) -> None:
    assert (await web.post("/devices/pair", json={"code": "ABCD-EFGH"})).status_code == 404
    code = (await web.post("/device/pair/start", json=START)).json()["code"]
    await web.post("/devices/pair", json={"code": code})
    wrong = await web.post("/devices/pair/confirm", json={"code": code, "number": "00"})
    assert wrong.status_code == 409
    assert fake.pcs == {}


async def test_more_than_ten_starts_are_too_many(web: httpx.AsyncClient) -> None:
    codes = [(await web.post("/device/pair/start", json=START)).status_code for _ in range(11)]
    assert codes == [200] * 10 + [429]


async def test_guessing_codes_is_limited(web: httpx.AsyncClient) -> None:
    guess = {"code": "ABCD-EFGH"}
    codes = [(await web.post("/devices/pair", json=guess)).status_code for _ in range(11)]
    assert codes == [404] * 10 + [429]


@pytest.mark.parametrize("change", [{"public_key": "nope"}, {"name": " "}, {"name": "x" * 61}])
async def test_a_broken_start_is_refused(web: httpx.AsyncClient, change: dict[str, str]) -> None:
    assert (await web.post("/device/pair/start", json={**START, **change})).status_code == 422


USER_ROUTES = [
    ("POST", "/devices/pair", {"code": "ABCD-EFGH"}),
    ("POST", "/devices/pair/confirm", {"code": "ABCD-EFGH", "number": "10"}),
    ("GET", "/devices", None),
    ("PATCH", f"/devices/{uuid4()}", {"paused": True}),
    ("DELETE", f"/devices/{uuid4()}", None),
    ("DELETE", f"/devices/{uuid4()}/always", None),
    ("GET", "/approvals", None),
    ("POST", f"/approvals/{uuid4()}", {"approve": True}),
]


@pytest.mark.parametrize(("method", "path", "body"), USER_ROUTES)
async def test_only_the_admin_for_now(
    on: Settings, fake_redis: Any, fake: FakeStore, method: str, path: str, body: Any
) -> None:
    guest = SimpleNamespace(id=uuid4(), is_admin=False, display_name="G")
    async with _client(on, fake_redis, fake, guest) as c:
        assert (await c.request(method, path, json=body)).status_code == 403
    beta = on.model_copy(update={"desktop_access": "all"})
    async with _client(beta, fake_redis, fake, guest) as c:
        assert (await c.request(method, path, json=body)).status_code != 403


@pytest.mark.parametrize(("method", "path", "body"), USER_ROUTES)
async def test_signed_out_is_refused(
    on: Settings, fake_redis: Any, fake: FakeStore, method: str, path: str, body: Any
) -> None:
    async with _client(on, fake_redis, fake, None) as c:
        assert (await c.request(method, path, json=body)).status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "body"), [*USER_ROUTES, ("POST", "/device/pair/start", START)]
)
async def test_without_a_signing_key_only_this_is_off(
    settings: Settings, fake_redis: Any, fake: FakeStore, method: str, path: str, body: Any
) -> None:
    async with _client(settings, fake_redis, fake) as c:
        assert (await c.request(method, path, json=body)).status_code == 503
        assert (await c.get("/healthz")).status_code == 200


async def test_a_broken_signing_key_stops_the_start_without_showing_it(
    settings: Settings, fake_redis: Any
) -> None:
    bad = settings.model_copy(update={"device_signing_key": SecretStr("not-a-key")})
    with pytest.raises(ValueError, match="BUDBYTE_DEVICE_SIGNING_KEY") as error:
        async with LifespanManager(create_app(bad, redis=fake_redis)):
            pass
    assert "not-a-key" not in str(error.value)


def test_the_line_says_why_it_is_closed(on: Settings) -> None:
    """No database here, so no hub: the PC is told to try again later."""
    redis = fakeredis.FakeAsyncRedis(decode_responses=True)
    with (
        TestClient(create_app(on, redis=redis)) as c,
        c.websocket_connect("/device/ws") as ws,
        pytest.raises(WebSocketDisconnect) as end,
    ):
        ws.receive_text()
    assert end.value.code == 1013


def test_too_many_connections_from_one_place(on: Settings) -> None:
    redis = fakeredis.FakeAsyncRedis(decode_responses=True)
    app = create_app(on, redis=redis)
    codes: list[int] = []

    class Closing:
        async def serve(self, ws: WebSocket) -> None:
            await ws.accept()
            await ws.close(4401)

    with TestClient(app) as c:
        app.state.hub = Closing()
        for _ in range(61):
            with c.websocket_connect("/device/ws") as ws, pytest.raises(WebSocketDisconnect) as end:
                ws.receive_text()
            codes.append(end.value.code)
    assert codes == [4401] * 60 + [4429]


async def test_devices_show_whether_they_are_reachable(
    web: httpx.AsyncClient, fake: FakeStore, fake_redis: Any, keys: RedisKeys
) -> None:
    on_pc, off_pc, held = (fake.pc(USER.id, n) for n in ("On", "Off", "Held"))
    for pc in (on_pc, held):
        await presence.set_online(fake_redis, keys, pc.id)
    fake.pc(uuid4(), "Not mine")
    got = await web.patch(f"/devices/{held.id}", json={"paused": True})
    assert got.json()["status"] == "paused"
    listed = {d["name"]: d["status"] for d in (await web.get("/devices")).json()}
    assert listed == {"On": "online", "Off": "offline", "Held": "paused"}
    assert (await web.delete(f"/devices/{off_pc.id}")).status_code == 204
    assert (await web.delete(f"/devices/{off_pc.id}")).status_code == 404


async def test_answering_on_the_web(
    web: httpx.AsyncClient, fake: FakeStore, fake_redis: Any, keys: RedisKeys, on: Settings
) -> None:
    pc = fake.pc(USER.id)
    await presence.set_online(fake_redis, keys, pc.id)
    desk = DesktopService(fake.scope, fake_redis, keys, on.desktop_access, lambda: NOW)
    asked = await desk.request(USER, pc, Lock(), channel="web", reason="lock it", chat_id=None)
    (waiting,) = (await web.get("/approvals")).json()
    assert waiting["summary"] == "Lock Desk PC"
    assert (waiting["tier"], waiting["device"]) == (1, "Desk PC")
    path = f"/approvals/{asked.action.id}"  # type: ignore[union-attr]
    first = (await web.post(path, json={"approve": True})).json()
    assert first["status"] == "approved"
    assert (await web.post(path, json={"approve": True})).json()["status"] == "already"
    assert (await web.get("/approvals")).json() == []
    assert (await web.post(f"/approvals/{uuid4()}", json={"approve": True})).status_code == 404


async def test_what_is_always_allowed_is_listed_and_can_be_taken_back(
    on: Settings, fake_redis: fakeredis.FakeAsyncRedis, fake: FakeStore
) -> None:
    pc, other = fake.pc(USER.id), fake.pc(USER.id, "Laptop")
    await fake.grant(None, USER.id, pc.id, Lock())
    await fake.grant(None, USER.id, other.id, OpenApp(name="Spotify"))
    async with _client(on, fake_redis, fake) as web:
        listed = {d["name"]: d["always"] for d in (await web.get("/devices")).json()}
        assert listed == {"Desk PC": ["lock"], "Laptop": ["open Spotify"]}
        assert (await web.delete(f"/devices/{pc.id}/always")).status_code == 204
        listed = {d["name"]: d["always"] for d in (await web.get("/devices")).json()}
        assert listed == {"Desk PC": [], "Laptop": ["open Spotify"]}
