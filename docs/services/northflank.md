# Northflank (api, worker, cron jobs, Redis)

**Status: not started.** Next after Neon.

Hosts the FastAPI api, the worker, the two cron jobs and the Redis addon, on the free Sandbox plan (no card). Full click-by-click: [../runbooks/deploy.md](../runbooks/deploy.md) section 3.

## To record here when done
- Project name and region (choose a **US East** region to match Neon).
- Services created: `api`, `worker`, `cron-nightly`, `cron-maint`; Redis addon.
- Secret group `budbyte-prod` (names of variables only).
- Public api URL (not a secret) and the `/readyz` result.

## Env vars it needs
`BUDBYTE_ENVIRONMENT`, `BUDBYTE_DATABASE_URL`, `BUDBYTE_REDIS_URL`, `BUDBYTE_TELEGRAM_BOT_TOKEN`, `BUDBYTE_TELEGRAM_WEBHOOK_SECRET`, `BUDBYTE_TELEGRAM_PATH_SECRET`, `BUDBYTE_WEB_ORIGIN`, optional `BUDBYTE_SENTRY_DSN`; worker also `BUDBYTE_RUN_MIGRATIONS_ON_STARTUP=false`.

## Blocked on
PR #1 merged to `main` (Northflank deploys from `main`).
