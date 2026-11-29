from budbyte_api.redis_keys import RedisKeys


def test_every_key_carries_the_prefix() -> None:
    k = RedisKeys("prod:")
    keys = [
        k.queue("interactive"),
        k.queue_wake(),
        k.processing("w1"),
        k.workers(),
        k.tg_update(5),
        k.tg_chat_rate(7),
        k.login_code("h"),
        k.auth_rate("ip", "1.2.3.4"),
        k.cooldown("groq", "m"),
        k.model_usage("2026-11-29", "groq", "m"),
        k.user_credits("2026-11-29", "u1"),
        k.llm_cache("d"),
    ]
    assert all(key.startswith("prod:") for key in keys)
    assert k.queue("interactive") == "prod:queue:interactive"


def test_prefixes_keep_dev_and_prod_apart() -> None:
    assert RedisKeys("dev:").tg_update(1) != RedisKeys("prod:").tg_update(1)
