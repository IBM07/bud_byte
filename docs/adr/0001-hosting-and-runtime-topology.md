# 1. Hosting and runtime topology

Date: 2026-11-15 · Status: accepted

## Context
The whole system has to run on free tiers with no credit card, stay always reachable for Telegram and the desktop daemon, and be production-ready from day one. In November 2026 these options were verified as unsuitable:
- Koyeb, Fly.io, Railway and Cloud Run end up needing a card.
- Hugging Face Docker Spaces are paid.
- Render's free Postgres is deleted after 30 days.
- Cloudflare Workers have a 10 ms CPU limit, which rules out Python agents.

## Decision
> **Superseded in part on 2026-11-29:** Northflank needs a card, so the api runs on Render. The table shows what runs **now**; the original Northflank plan is kept below it for history.

| Piece | Host now (2026-11-29) |
|---|---|
| `api` with the worker in-process (one Docker image) | **Render free** web service, Virginia, sleeps after 15 min idle (`infra/render.yaml`) |
| `cron-nightly`, `cron-maint` | Not scheduled yet (no-ops); scheduled GitHub Actions in Phases 3 and 7 |
| Redis (queues, rate limits, locks, cache) | **Upstash free**, us-east-1 (shared with dev for now; new account before real users) |
| Postgres 17 + pgvector | Neon Free |
| Web (Next.js) | Vercel Hobby, https://budbyte.vercel.app (`/api/*` rewritten to the api) |

Original plan (2026-11-15): `api` + `worker` as 2 always-on Northflank Sandbox services, 2 Northflank cron jobs, and Redis as the Northflank addon.

| Piece | Host (original) |
|---|---|
| Postgres 17 + pgvector | Neon Free |
| Web (Next.js) | Vercel Hobby. `/api/*` is rewritten to the api so cookies stay first-party. |

There is **no Cloudflare Worker**. The always-on api receives the Telegram webhook directly, so a second runtime would only add a deploy and a place for secrets.

## Consequences
- **Fewer moving parts:** one image, one config schema (`BUDBYTE_*` env).
- **Neon budget:** 100 CU-h/month and scale-to-zero, so nothing may poll Postgres. Scheduling uses Redis, and connections are short-lived (`pool_recycle=300`).
- **Fallback, now in use (2026-11-29):** Render free (`infra/render.yaml`). Northflank's create-service form requires a payment method, which breaks the no-card rule, so the fallback became the host. The worker runs in-process (`BUDBYTE_INPROCESS_WORKER=true`, built 2026-11-29, supervised and covered by `/readyz`). Crons are **not scheduled yet**: `budbyte-cron` is still a no-op, and scheduled GitHub Actions calling authenticated endpoints get added when the jobs have real work (Phases 3 and 7). Redis is Upstash instead of a Northflank addon. Cost: the service sleeps after 15 min idle (first reply after a quiet spell ~30-60 s).
- **Vercel Hobby is non-commercial.** We move the web app before monetising.
