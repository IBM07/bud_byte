# Urgent

Ordered: most urgent first.

Nothing is broken. Where we are: [current-phase.md](current-phase.md).

1. **Separate the dev database** ([blocked-on-user.md](blocked-on-user.md) U8). Until then, running the api locally can migrate the production database and stop production from starting.
2. **Decide Phase 5 ticket 14 timing** (UI quality pass now, or in Phase 8).
3. **Silence the secret-scan false positive** on `services/api/tests/test_logging.py` (`.gitleaksignore`), so the next change to that file doesn't turn CI red ([known-issues.md](known-issues.md)).
4. Optional: Sentry ([../services/observability.md](../services/observability.md)).

While production is live, follow the Redis key-prefix rules in [../services/upstash.md](../services/upstash.md).
