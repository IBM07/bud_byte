from budbyte_api.redis_keys import RedisKeys


def test_every_key_carries_the_prefix() -> None:
    k = RedisKeys("prod:")
    keys = [
        k.queue("interactive"),
        k.queue_wake(),
        k.processing("w1"),
        k.workers(),
        k.nudge_due(),
        k.nudge_sent("c", "c1", 5),
        k.nudge_count("u1", "2026-12-28"),
        k.todo_message(7, 5),
        k.tg_reply("b1"),
        k.tg_update(5),
        k.tg_chat_rate(7),
        k.login_code("h"),
        k.auth_rate("ip", "1.2.3.4"),
        k.cooldown("groq", "m"),
        k.model_usage("2026-11-29", "groq", "m"),
        k.user_credits("2026-11-29", "u1"),
        k.llm_cache("d"),
        k.embed_calls("2026-12-13"),
        k.rerank_calls("2026-12-16"),
        k.rerank_user_calls("2026-12-16", "u1"),
        k.profile_propose_lock("u1"),
    ]
    assert all(key.startswith("prod:") for key in keys)
    assert k.queue("interactive") == "prod:queue:interactive"


def test_prefixes_keep_dev_and_prod_apart() -> None:
    assert RedisKeys("dev:").tg_update(1) != RedisKeys("prod:").tg_update(1)


def test_memory_keys() -> None:
    k = RedisKeys("prod:")
    assert k.embed_calls("2026-12-13") == "prod:llm:embed_calls:2026-12-13"
    assert k.profile_propose_lock("u1") == "prod:memory:profile_propose_lock:u1"
    assert k.rerank_calls("2026-12-16") == "prod:llm:rerank_calls:2026-12-16"
    assert k.rerank_user_calls("2026-12-16", "u1") == "prod:llm:rerank_user_calls:2026-12-16:u1"
