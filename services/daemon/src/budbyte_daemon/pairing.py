"""Pair this PC with an account: show a code and a number, then wait for the owner."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import BaseModel, ConfigDict, ValidationError

from budbyte_daemon.config import write_file
from budbyte_daemon.connection import line_url
from budbyte_daemon.keys import Keys
from budbyte_protocol.signing import pair_text, public_key_to_text, sign_text

log = logging.getLogger(__name__)

ASK_EVERY = 2.0
TRIES = 300  # ten minutes, as long as a code lives


class PairingError(Exception):
    def __init__(self, code: Literal["denied", "expired", "refused"]) -> None:
        super().__init__(code)
        self.code = code


class Identity(BaseModel):
    """Who this PC is to the server. The private key is not in here."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    server: str
    device_id: UUID
    server_key: str
    owner: str


class IdentityStore:
    def __init__(self, folder: Path) -> None:
        self._path = folder / "identity.json"

    def load(self) -> Identity | None:
        try:
            return Identity.model_validate_json(self._path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValidationError):
            return None

    def save(self, identity: Identity) -> None:
        write_file(self._path, identity.model_dump_json(indent=2))

    def forget(self) -> None:
        self._path.unlink(missing_ok=True)


async def pair(
    http: httpx.AsyncClient,
    server: str,
    name: str,
    keys: Keys,
    *,
    show: Callable[[str, str], None],
    sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
) -> Identity:
    """``show`` gets the code to type and the number to pick. Raises ``PairingError``, or an
    ``httpx`` error when the server can't be reached to begin with."""
    line_url(server)  # refuses an unencrypted address
    server = server.rstrip("/")
    key = Ed25519PrivateKey.generate()
    start = {"name": name, "public_key": public_key_to_text(key.public_key())}
    answer = await http.post(f"{server}/device/pair/start", json=start)
    if answer.is_client_error:
        raise PairingError("refused")
    answer.raise_for_status()
    code = str(answer.json()["code"])
    show(code, str(answer.json()["number"]))
    ask = {"code": code, "signature": sign_text(key, pair_text(code))}
    for _ in range(TRIES):
        await sleep(ASK_EVERY)
        try:
            answer = await http.post(f"{server}/device/pair/status", json=ask)
            answer.raise_for_status()
        except httpx.HTTPError as exc:
            log.info("pairing: %s", type(exc).__name__)
            continue
        got: dict[str, Any] = answer.json()
        if got["status"] == "done":
            identity = Identity(
                server=server,
                device_id=got["device_id"],
                server_key=got["server_key"],
                owner=got["owner"],
            )
            keys.save(identity.device_id, key)
            return identity
        if got["status"] in ("denied", "expired"):
            raise PairingError(got["status"])
    raise PairingError("expired")
