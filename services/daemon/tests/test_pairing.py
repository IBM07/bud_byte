"""Pairing this PC: a new key each time, and it leaves this PC only as its public half."""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from budbyte_daemon.keys import MemoryKeys
from budbyte_daemon.pairing import Identity, IdentityStore, PairingError, pair
from budbyte_protocol.signing import (
    pair_text,
    private_key_to_text,
    proves,
    public_key_from_text,
    public_key_to_text,
)

SERVER = public_key_to_text(Ed25519PrivateKey.generate().public_key())
DEVICE = uuid4()
URL = "https://api.example.com"


class Api:
    def __init__(self, *answers: dict[str, Any] | int) -> None:
        self.answers = list(answers)
        self.seen: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.seen.append((request.url.path, body))
        if request.url.path == "/device/pair/start":
            shown = {"code": "ABCD-EFGH", "number": "42", "expires_at": "2026-12-31T09:10:00Z"}
            return httpx.Response(200, json=shown)
        answer = self.answers.pop(0)
        if isinstance(answer, int):
            return httpx.Response(answer)
        return httpx.Response(200, json=answer)


DONE = {"status": "done", "device_id": str(DEVICE), "server_key": SERVER, "owner": "Sam"}


async def _pair(api: Api, keys: MemoryKeys) -> tuple[Identity, list[tuple[str, str]]]:
    shown: list[tuple[str, str]] = []

    async def sleep(_seconds: float) -> None: ...

    async with httpx.AsyncClient(transport=httpx.MockTransport(api)) as http:
        found = await pair(
            http, URL, "Desk PC", keys, show=lambda code, n: shown.append((code, n)), sleep=sleep
        )
    return found, shown


async def test_the_code_and_number_are_shown_and_the_key_is_kept() -> None:
    api, keys = Api({"status": "pending"}, DONE), MemoryKeys()
    identity, shown = await _pair(api, keys)
    assert shown == [("ABCD-EFGH", "42")]
    assert identity == Identity(server=URL, device_id=DEVICE, server_key=SERVER, owner="Sam")
    key = keys.load(DEVICE)
    assert key is not None
    start, status = api.seen[0][1], api.seen[1][1]
    assert start == {"name": "Desk PC", "public_key": public_key_to_text(key.public_key())}
    public = public_key_from_text(start["public_key"])
    assert proves(public, pair_text("ABCD-EFGH"), status["signature"])
    assert private_key_to_text(key) not in str(api.seen)


async def test_each_pairing_makes_a_new_key() -> None:
    first, second = Api(DONE), Api(DONE)
    await _pair(first, MemoryKeys())
    await _pair(second, MemoryKeys())
    assert first.seen[0][1]["public_key"] != second.seen[0][1]["public_key"]


@pytest.mark.parametrize("ending", ["denied", "expired"])
async def test_a_refusal_keeps_nothing(ending: str) -> None:
    keys = MemoryKeys()
    with pytest.raises(PairingError) as end:
        await _pair(Api({"status": ending}), keys)
    assert end.value.code == ending
    assert keys.load(DEVICE) is None


async def test_a_hiccup_while_waiting_is_not_the_end() -> None:
    identity, _ = await _pair(Api(502, 429, DONE), MemoryKeys())
    assert identity.owner == "Sam"


async def test_a_server_that_never_answers_ends_it() -> None:
    with pytest.raises(PairingError) as end:
        await _pair(Api(*[502] * 400), MemoryKeys())
    assert end.value.code == "expired"


async def test_an_open_address_is_refused_before_anything_is_sent() -> None:
    api = Api()

    def show(_code: str, _number: str) -> None: ...

    async with httpx.AsyncClient(transport=httpx.MockTransport(api)) as http:
        with pytest.raises(ValueError, match="https"):
            await pair(http, "http://api.example.com", "x", MemoryKeys(), show=show)
    assert api.seen == []


def test_the_identity_survives_a_restart_and_can_be_forgotten(tmp_path: Any) -> None:
    store = IdentityStore(tmp_path)
    assert store.load() is None
    identity = Identity(server=URL, device_id=DEVICE, server_key=SERVER, owner="Sam")
    store.save(identity)
    assert IdentityStore(tmp_path).load() == identity
    store.forget()
    store.forget()
    assert store.load() is None
    (tmp_path / "identity.json").write_text("{broken")
    assert store.load() is None
