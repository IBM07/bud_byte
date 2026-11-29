Status: done
Type: feature
Blocked by: 03, 04
Acceptance: unit tests (fakeredis + injected clock): credits scale with headroom; ladder full -> small -> no_llm/queued; the eval lane needs >40% headroom; BYOK skips the cap; cache hit/miss rules; Fernet round trip; PUT with an invalid key -> 422; keys are never returned or logged

# Quota, degradation ladder, cache, BYOK
Implement "Quota and BYOK" in ../spec.md:
- `llm/quota.py`: `RedisQuotaGuard`
- `llm/cache.py`: `RedisResponseCache`
- `llm/byok.py`: Fernet encrypt/decrypt and `DbKeyResolver`
- `routes/settings.py`: the providers and usage endpoints, session required
- `llm/factory.py`: `build_gateway(settings, redis, engine)`, which the app uses to build `app.state.gateway`
- tests
