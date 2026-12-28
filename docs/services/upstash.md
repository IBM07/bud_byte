# Upstash (Redis)

**Status: done and verified 2026-11-28.** Used for local development **and, for now, production**.

**Shared for now (decided 2026-11-29):** production (Render) uses this same `budbyte-dev` database. Before real users arrive, create a **new Upstash account** with a new production database and switch Render to it.

### Key prefix rule (Phase 2)
Every Redis key carries `BUDBYTE_REDIS_KEY_PREFIX` through `RedisKeys`: `prod:` in production (set in `infra/render.yaml`), `dev:` locally. So dev and production no longer collide on queue, dedupe, rate-limit or login-code keys.
- A local worker or in-process worker is OK **only with a non-prod prefix** (`dev:`).
- Local Telegram testing uses the **dev bot via long polling** (`budbyte-dev-poll`), which refuses the `prod:` prefix. Never point the dev bot's webhook at a local api.
- The two environments still share the same database's command budget.

### Older safeguards (before the prefix existed; still sensible for unprefixed keys)
- **Don't run a local worker** (`budbyte-worker`, or the api with `BUDBYTE_INPROCESS_WORKER=true`) while production is live. Both read the same queue, so the local one can take a real Telegram message and reply with the dev bot token (which fails) or drop it.
- **Don't point the dev bot's webhook at a local api** while production is live. The local api puts dev updates on the shared queue, where production's worker picks them up and answers with the production bot (which fails). Dev and production also share the Telegram dedupe keys and the per-chat rate-limit counter (`rl:tg:chat:<id>`), so dev traffic from your own chat can make production drop your messages for a minute.
- Safe while production is live: unit tests (they use fake Redis) and a local api that receives no Telegram traffic.
- Done in Phase 2: every key is prefixed (see above).
- The 500k commands/month are shared: production's 24/7 worker uses ~105k, plus dev use. Watch the Usage tab.
- Resetting the password breaks dev and production at once: update `.env`, `.env.prod` and Render together.

### Switching later (before real users)
1. Sign up for a new Upstash account (free, no card) and create a database (us-east-1, TLS on).
2. Put its `rediss://` URL in `.env.prod` and in the Render service's Environment tab (`BUDBYTE_REDIS_URL`), then redeploy.
3. Check `/readyz` shows redis `ok`. Jobs still queued in the old database are not moved, and the new database has none of the old dedupe keys, so a Telegram retry of a recent message could get a second reply. Switch at a quiet moment.
4. Update this file, `docs/status/decisions.md` and the deploy runbook.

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
- **500k commands a month** (free), 10 GB bandwidth, 250 MB storage (shown on the database page).
- Each worker BLPOP counts as one command whether it waits or not. At the old 2 s idle wait a 24/7 worker would use ~1.3M a month; at the current 25 s (`BUDBYTE_WORKER_BLOCK_SECONDS`, PR #5) it's ~105k. That is one idle 25 s blocking call per worker, about 100k a month **per worker**, so keep one worker per environment. Health probes, dedupe, rate limits and later crons add to that.
- Don't add `socket_timeout` to the URL: the api rejects it (the timeout is derived from the idle wait).

## Verification (2026-11-28)
Run by Claude without printing the URL:
- Scheme `rediss`, host `smiling-squid-227590.upstash.io` (not secret).
- PING -> True; SET / GET / DELETE of a throwaway key worked.
- Worker ran live for 32 s at the 25 s wait: started, completed a full idle wait, no timeout errors.
- Confirmed a cancelled BLPOP on real Redis doesn't swallow the next job (2026-11-29).

## If something goes wrong
- Password leaked: Upstash console, database, Settings, reset the password; update `.env`, `.env.prod` and the Render service's Environment tab (production shares this database for now).
- Commands running out: check the Usage tab; raise `BUDBYTE_WORKER_BLOCK_SECONDS` (max 25) or stop idle local workers.
- `TimeoutError` on idle: make sure the URL has no `socket_timeout` option and the code is at or after `3ff16a5`.

## QStash: the keep-awake tick (Phase 4, set up 2026-12-28, US Region)
QStash is a scheduler in the same Upstash account. Every 10 minutes it calls `POST /internal/tick` on the production api, so Render never sleeps and nudges go out on time ([ADR 0009](../adr/0009-nudge-scheduler.md)). That is 144 calls a day; check it against the free daily limit shown in the console. **If any step asks for a card, stop.**

Done by the owner on 2026-12-28, keys and schedule both in **US Region** (each region has its own keys). To set it up again (never for the dev api):
1. Upstash console, QStash, Signing Keys: copy the current and the next key into Render (Environment) and `.env.prod` as `BUDBYTE_QSTASH_CURRENT_SIGNING_KEY` and `BUDBYTE_QSTASH_NEXT_SIGNING_KEY`.
2. After the deploy: QStash, Schedules, create one. Destination: `https://<the Render api host>/internal/tick`, exactly as in [render.md](render.md) (the signature covers the address). Method `POST`, empty body, cron `*/10 * * * *`, retries 0 (add the header `Upstash-Retries: 0`; the default is 3).
3. Check: the schedule's log shows 200.

| Answer | Meaning |
|---|---|
| 200 `{"queued": n}` | Working |
| 401 | Wrong key or wrong address |
| 503 | The keys are not set on Render |

Rotating keys: roll them in the console, then update both variables. The old "next" key becomes "current", so nothing breaks in between.

**Redis budget with nudges:** the minute ticker adds about 43k commands a month to the ~147k an always-on worker uses, out of 500k shared with dev.
