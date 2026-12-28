# Urgent

Ordered: most urgent first.

Everything unfinished is in [../open-work/README.md](../open-work/README.md), in order. Where we are: [current-phase.md](current-phase.md).

1. **Three of six AI providers are dead, and evals share the live app's quota:** [../open-work/02-ai-providers-and-quota.md](../open-work/02-ai-providers-and-quota.md).
2. **Finish Phase 4:** [../open-work/01-finish-phase-4.md](../open-work/01-finish-phase-4.md).
3. **Decide Phase 5 ticket 14 timing** (UI quality pass now, or in Phase 8).
4. **Silence the secret-scan false positive** on `services/api/tests/test_logging.py` (`.gitleaksignore`), so the next change to that file doesn't turn CI red ([known-issues.md](known-issues.md)).
5. Optional: Sentry ([../services/observability.md](../services/observability.md)).

While production is live, follow the Redis key-prefix rules in [../services/upstash.md](../services/upstash.md).
