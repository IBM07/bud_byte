# Upstash (Redis)

**Status: done and verified 2026-11-28.** Used for local development. Production (Render) uses Upstash too, in a **separate** database (`budbyte-prod`), so a local worker never takes production jobs.

Redis holds the job queue (priority lanes the worker drains), Telegram update dedupe and per-chat rate limits. Free plan, no card.

## What we set up
| Item | Value |
|---|---|
| Account | Created by the owner on upstash.com (free plan), set up with a guarded Claude-in-Chrome prompt |
| Database | `budbyte-dev` |
| Plan | Free ($0). No payment method requested |
| Region | AWS us-east-1 (N. Virginia), "Global" type with no read regions. Same region as Neon |
| TLS | On. The URL must start with `rediss://` (two s's) |
| Where the URL lives | `.env` as `BUDBYTE_REDIS_URL` (gitignored). Never in code, logs or docs |

## Free plan limits to remember
- **500k commands a month**, 10 GB bandwidth, 250 MB storage (shown on the database page).
- Each worker BLPOP counts as one command whether it waits or not. At the old 2 s idle wait a 24/7 worker would use ~1.3M a month; at the current 25 s (`BUDBYTE_WORKER_BLOCK_SECONDS`, PR #5) it's ~105k. Health probes, dedupe, rate limits and later crons add to that.
- Don't add `socket_timeout` to the URL: the api rejects it (the timeout is derived from the idle wait).

## Verification (2026-11-28)
Run by Claude without printing the URL:
- Scheme `rediss`, host `smiling-squid-227590.upstash.io` (not secret).
- PING -> True; SET / GET / DELETE of a throwaway key worked.
- Worker ran live for 32 s at the 25 s wait: started, completed a full idle wait, no timeout errors.
- Confirmed a cancelled BLPOP on real Redis doesn't swallow the next job (2026-11-29).

## If something goes wrong
- Password leaked: Upstash console, database, Settings, reset the password; update `.env`, and the Render service's Environment tab if production uses that database.
- Commands running out: check the Usage tab; raise `BUDBYTE_WORKER_BLOCK_SECONDS` (max 25) or stop idle local workers.
- `TimeoutError` on idle: make sure the URL has no `socket_timeout` option and the code is at or after `3ff16a5`.
