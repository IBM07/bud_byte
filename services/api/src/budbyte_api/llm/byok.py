"""BYOK: Fernet encryption of a user's own provider keys and the DB-backed KeyResolver.

Never log or return a key. Failures log the provider id only.
"""

from __future__ import annotations

from uuid import UUID

import structlog
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from budbyte_api import repo
from budbyte_api.settings import Settings

log = structlog.get_logger()


class EncryptionNotConfiguredError(RuntimeError):
    """BUDBYTE_ENCRYPTION_KEY is missing or not a valid Fernet key."""


class DecryptionFailedError(Exception):
    """The ciphertext is corrupt or was encrypted with a different key."""


def _fernet(settings: Settings) -> Fernet:
    if settings.encryption_key is None:
        raise EncryptionNotConfiguredError("BUDBYTE_ENCRYPTION_KEY is not set")
    try:
        return Fernet(settings.encryption_key.get_secret_value().encode())
    except (ValueError, TypeError) as exc:
        raise EncryptionNotConfiguredError(
            "BUDBYTE_ENCRYPTION_KEY is not a valid Fernet key (32 url-safe base64 bytes)"
        ) from exc


def encryption_configured(settings: Settings) -> bool:
    try:
        _fernet(settings)
    except EncryptionNotConfiguredError:
        return False
    return True


def encrypt_key(settings: Settings, plaintext: str) -> str:
    return _fernet(settings).encrypt(plaintext.encode()).decode()


def decrypt_key(settings: Settings, ciphertext: str) -> str:
    try:
        return _fernet(settings).decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise DecryptionFailedError("could not decrypt provider key") from exc


def last4(api_key: str) -> str:
    return api_key[-4:]


class DbKeyResolver:
    def __init__(self, factory: async_sessionmaker[AsyncSession], settings: Settings) -> None:
        self._factory = factory
        self._settings = settings

    async def user_keys(self, user_id: str) -> dict[str, str]:
        async with self._factory() as db:
            rows = await repo.list_provider_keys(db, UUID(user_id))
        keys: dict[str, str] = {}
        for row in rows:
            try:
                keys[row.provider] = decrypt_key(self._settings, row.ciphertext)
            except (DecryptionFailedError, EncryptionNotConfiguredError):
                log.warning("byok_decrypt_failed", provider=row.provider)
        return keys
