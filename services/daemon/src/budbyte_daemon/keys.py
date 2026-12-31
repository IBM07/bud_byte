"""Where this PC keeps its private key. Never in a file of ours."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


class Keys(Protocol):
    def load(self, device_id: UUID) -> Ed25519PrivateKey | None: ...
    def save(self, device_id: UUID, key: Ed25519PrivateKey) -> None: ...
    def delete(self, device_id: UUID) -> None: ...


class MemoryKeys:
    """For tests and development: gone when the program ends."""

    def __init__(self) -> None:
        self._keys: dict[UUID, Ed25519PrivateKey] = {}

    def load(self, device_id: UUID) -> Ed25519PrivateKey | None:
        return self._keys.get(device_id)

    def save(self, device_id: UUID, key: Ed25519PrivateKey) -> None:
        self._keys[device_id] = key

    def delete(self, device_id: UUID) -> None:
        self._keys.pop(device_id, None)
