"""Wire the production gateway: Redis quota + cache, DB-backed BYOK keys, tracing."""

from __future__ import annotations

from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from budbyte_api.db import session_factory
from budbyte_api.llm.byok import DbKeyResolver, encryption_configured
from budbyte_api.llm.cache import RedisResponseCache
from budbyte_api.llm.chains import ChainConfig, load_chains
from budbyte_api.llm.gateway import Gateway
from budbyte_api.llm.quota import RedisQuotaGuard
from budbyte_api.llm.types import KeyResolver, NoKeys
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings


def shared_providers(settings: Settings, chains: ChainConfig) -> set[str]:
    """Providers with a server-side key (and a resolvable base URL)."""
    out: set[str] = set()
    for name, spec in chains.providers.items():
        if not spec.shared:
            continue
        secret: object = getattr(settings, spec.key, None)
        has_key = isinstance(secret, SecretStr) and bool(secret.get_secret_value())
        if has_key and spec.resolve_base_url(settings) is not None:
            out.add(name)
    return out


def build_gateway(
    settings: Settings,
    redis: Redis,
    keys: RedisKeys,
    engine: AsyncEngine | None,
    *,
    chains: ChainConfig | None = None,
) -> Gateway:
    chains = chains or load_chains()
    available = shared_providers(settings, chains)
    resolver: KeyResolver = NoKeys()
    if engine is not None and encryption_configured(settings):
        resolver = DbKeyResolver(session_factory(engine), settings)
    return Gateway(
        settings,
        redis,
        keys,
        chains=chains,
        quota=RedisQuotaGuard(redis, keys, chains, settings, available_providers=available),
        key_resolver=resolver,
        cache=RedisResponseCache(redis, keys),
    )
