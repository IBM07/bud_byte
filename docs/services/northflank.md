# Northflank (history only: not used)

**Status: dropped 2026-11-29.** Creating a service requires a payment method (shown on the create-service form), which breaks the no-card rule. Hosting moved to Render: see [render.md](render.md). Kept for reference in case the rule changes.

Was planned to host the FastAPI api, the worker and the two cron jobs on the free Sandbox plan. **Nothing runs here.** Redis: Upstash ([upstash.md](upstash.md)), shared by dev and production for now. (Northflank itself was dropped; this page is history.) Full click-by-click: [../runbooks/deploy.md](../runbooks/deploy.md) section 3.

## To record here when done
- Project name and region (choose a **US East** region to match Neon).
- Services created: `api`, `worker`, `cron-nightly`, `cron-maint`; Redis addon.
- Secret group `budbyte-prod` (names of variables only).
- Public api URL (not a secret) and the `/readyz` result.

## Env vars it needs
`BUDBYTE_ENVIRONMENT`, `BUDBYTE_DATABASE_URL`, `BUDBYTE_REDIS_URL`, `BUDBYTE_TELEGRAM_BOT_TOKEN`, `BUDBYTE_TELEGRAM_WEBHOOK_SECRET`, `BUDBYTE_TELEGRAM_PATH_SECRET`, `BUDBYTE_WEB_ORIGIN`, optional `BUDBYTE_SENTRY_DSN`; worker also `BUDBYTE_RUN_MIGRATIONS_ON_STARTUP=false`.

## Blocked on
Only the owner creating the account. `main` is deployable (PR #1 merged 2026-11-15). This closes Phase 1's live half: see [../status/phase-1-audit.md](../status/phase-1-audit.md).
