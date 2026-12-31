"""Who may use a PC through BudByte, and how much."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from budbyte_api.auth.rate import allowed
from budbyte_api.models import User
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings, secret
from budbyte_protocol.signing import private_key_from_text

Access = Literal["admin", "all"]

ACTIONS_PER_HOUR = 60


def signing_key(settings: Settings) -> Ed25519PrivateKey | None:
    text = secret(settings.device_signing_key)
    if text is None:
        return None
    try:
        return private_key_from_text(text)
    except ValueError:
        # "from None": the original error may quote the key.
        raise ValueError("BUDBYTE_DEVICE_SIGNING_KEY is not a valid Ed25519 key") from None


def may_use(access: Access, user: User) -> bool:
    return access == "all" or user.is_admin


async def within_limit(redis: Any, keys: RedisKeys, user_id: UUID) -> bool:
    return await allowed(redis, keys, "desktop", str(user_id), ACTIONS_PER_HOUR, window=3600)
