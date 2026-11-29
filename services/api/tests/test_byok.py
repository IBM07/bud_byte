from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from budbyte_api import repo
from budbyte_api.llm import byok
from budbyte_api.llm.byok import (
    DbKeyResolver,
    DecryptionFailedError,
    EncryptionNotConfiguredError,
    decrypt_key,
    encrypt_key,
    last4,
)
from budbyte_api.settings import Settings


def settings_with(key: str | None) -> Settings:
    return Settings(
        environment="test",
        sentry_dsn=None,
        encryption_key=SecretStr(key) if key else None,
    )


def test_round_trip() -> None:
    s = settings_with(Fernet.generate_key().decode())
    cipher = encrypt_key(s, "sk-secret-1234")
    assert "sk-secret" not in cipher
    assert decrypt_key(s, cipher) == "sk-secret-1234"


def test_wrong_key_fails() -> None:
    cipher = encrypt_key(settings_with(Fernet.generate_key().decode()), "sk-secret-1234")
    with pytest.raises(DecryptionFailedError):
        decrypt_key(settings_with(Fernet.generate_key().decode()), cipher)


def test_missing_or_invalid_encryption_key() -> None:
    with pytest.raises(EncryptionNotConfiguredError):
        encrypt_key(settings_with(None), "x")
    with pytest.raises(EncryptionNotConfiguredError):
        encrypt_key(settings_with("not-a-fernet-key"), "x")
    assert byok.encryption_configured(settings_with(None)) is False


def test_last4() -> None:
    assert last4("sk-abcdef1234") == "1234"


class FakeSession:
    async def __aenter__(self) -> FakeSession:
        return self

    async def __aexit__(self, *a: object) -> None:
        return None


async def test_resolver_decrypts_and_skips_bad_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    s = settings_with(Fernet.generate_key().decode())
    other = settings_with(Fernet.generate_key().decode())
    rows = [
        SimpleNamespace(provider="groq", ciphertext=encrypt_key(s, "gsk-good-key")),
        SimpleNamespace(provider="gemini", ciphertext=encrypt_key(other, "stale-key-1234")),
    ]

    async def fake_list(db: Any, user_id: Any) -> list[Any]:
        return rows

    monkeypatch.setattr(repo, "list_provider_keys", fake_list)
    resolver = DbKeyResolver(lambda: FakeSession(), s)  # type: ignore[arg-type]
    assert await resolver.user_keys(str(uuid4())) == {"groq": "gsk-good-key"}
