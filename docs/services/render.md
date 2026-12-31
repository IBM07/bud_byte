# Render (backend hosting)

**Status: LIVE since 2026-11-29** (Phase 2 since 2026-12-12). Saving an environment variable with a deploy option restarts the service on the current commit; "Save only" changes nothing until the next deploy. Chosen the same day after Northflank turned out to need a card. One env var is still to add: `BUDBYTE_SENTRY_DSN` (below).

Hosts the FastAPI api as **one free web service** from `infra/render.yaml` (Docker, `infra/Dockerfile`). The worker loop runs inside the api process (`BUDBYTE_INPROCESS_WORKER=true`, PR #7). The two cron jobs are still no-ops, so there are **no scheduled workflows yet**; they become scheduled GitHub Actions when they get real work (Phases 3 and 7). Redis: Upstash. Database: Neon.

## Free plan limits to remember
- Sleeps after 15 min without traffic; the next request wakes it (~30-60 s). Telegram retries webhooks, and the api dedupes updates.
- 750 instance hours a month per workspace (enough for one always-on service).
- 512 MB RAM. Re-check fastembed's RAM here before Phase 3.
- No free background workers or cron jobs, hence the in-process worker (and, later, GitHub Actions for crons).
- If Render asks for a card during sign-up (it sometimes does as an anti-fraud check), stop: same rule as Northflank.

## Steps
Click-by-click: [../runbooks/deploy.md](../runbooks/deploy.md) section 3. Auto-deploy is set to run only after CI passes (`autoDeployTrigger: checksPass`).

## If something goes wrong
- Bad deploy: Deploys list, previous deploy, **Rollback**.
- Redis is the shared `budbyte-dev` Upstash database for now; switching to a new account before real users is in `docs/services/upstash.md`.
- A secret leaked or rotated (Neon, Upstash, bot token): update it in the Render service's Environment tab, then redeploy.

## What we set up (2026-11-29, no secrets)
| Item | Value |
|---|---|
| Account | The owner's Render account (signed up with GitHub; which login is recorded privately, not in this public repo) |
| Workspace | **IBM_Space** (`tea-d4dmm38dl3ps73e7uut0`). Not "IBM's workspace" (`tea-daodou142hec739f33hg`), which holds the owner's unrelated FinTrack service. Never touch other services in either workspace (IBM_Space also has a suspended `finance-tracker-api`). |
| Blueprint | `budbyte` (`exs-dc5lujui0phs73e8kotg`), repo `IBM07/bud_byte`, branch `main`, path `infra/render.yaml` |
| Service | `budbyte-api` (`srv-dc5m9hs9v7es73b4f8dg`), web service, Docker, **free**, region **virginia** |
| URL | https://budbyte-api.onrender.com |
| Auto-deploy | `checksPass` (deploys only after GitHub CI is green) |
| First deploy | `dep-dc5m9ic9v7es73b4f9o0`, commit `8d4d872`, live in ~45 s |
| Env vars from the blueprint | `BUDBYTE_ENVIRONMENT=production`, `BUDBYTE_INPROCESS_WORKER=true`, `BUDBYTE_WORKER_BLOCK_SECONDS=25` |
| Env vars pasted by the owner from `.env.prod` (names only) | `BUDBYTE_DATABASE_URL`, `BUDBYTE_REDIS_URL`, `BUDBYTE_TELEGRAM_BOT_TOKEN` (prod bot), `BUDBYTE_TELEGRAM_WEBHOOK_SECRET`, `BUDBYTE_TELEGRAM_PATH_SECRET`, `BUDBYTE_TELEGRAM_BOT_USERNAME`, `BUDBYTE_ADMIN_TELEGRAM_ID`, `BUDBYTE_GROQ_API_KEY`, `BUDBYTE_GEMINI_API_KEY`, `BUDBYTE_WEB_ORIGIN` (placeholder) |
| Not set yet | `BUDBYTE_SENTRY_DSN` |

## Verification (2026-11-29)
- Startup logs: `migrations.done`, `api.started environment=production inprocess_worker=true`, `worker.started block_seconds=25.0`, no errors. (`GET /` 404 is normal: the api has no home page.)
- `/healthz` 200 `{"status":"ok"}`; `/readyz` 200 with **database ok, redis ok, worker ok**.
- Telegram webhook for **@prod_budbyte_bot** set with `uv run --env-file .env.prod budbyte-set-webhook https://budbyte-api.onrender.com`; `getWebhookInfo`: no errors, 0 pending, `allowed_updates` message + callback_query.
- Telegram round trip **confirmed 2026-11-29 03:37 IST**: `/start` + 4 messages to @prod_budbyte_bot, 5 `pong 🏓 DB time: …` replies, each within seconds.

## Env vars added after the first deploy
Set them in the Render dashboard: IBM_Space > budbyte-api > **Environment** > edit > **Save, rebuild, and deploy** (not "Save only", which stores the value without applying it until the next deploy). Also update `.env.prod` so the two stay in sync.

| Variable | Now | Set it to | When |
|---|---|---|---|
| `BUDBYTE_WEB_ORIGIN` | **`https://budbyte.vercel.app`** (set by the owner 2026-11-29; redeploy `dep-dc5mj0mi0phs73eao8ug` live) | done | Read by the sign-in Origin check since Phase 2 (no CORS middleware: browser calls go through Vercel's `/api/*` rewrite, so they are same-origin). Phase 2 uses it for sign-in links/redirects; add CORS only if a browser ever calls the api directly. |
| `BUDBYTE_SESSION_SECRET`, `BUDBYTE_ENCRYPTION_KEY`, `BUDBYTE_TELEGRAM_BOT_USERNAME` | set by the owner 2026-12-11 (values in `.env.prod`) | done | Production does not start without them |
| `BUDBYTE_DEVICE_SIGNING_KEY` | not set (PC routes answer 503) | The one in `.env.prod` (made 2026-12-31). Not the one in `.env`, which is for dev. The Render CLI can't set variables, so paste it in the dashboard; "Save only" is enough, the next deploy picks it up | Before Phase 6 PR A is merged. Changing it later means pairing every PC again |
| `BUDBYTE_SENTRY_DSN` | not set (Sentry off; the api treats blank as off) | The DSN of a Sentry **Python** project (free Developer plan) | When Sentry is set up (`docs/services/observability.md`). Then trigger a test error and check it arrives with no secrets. |

Make a signing key in your own terminal (it prints the key, so don't paste it in a chat):

```
uv run python -c "from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey as K; from budbyte_protocol.signing import private_key_to_text as t; print(t(K.generate()))"
```

## Render CLI (Claude uses it for deploys, logs, health)
- Installed 2026-11-29: v2.39.0 from the official `render-oss/cli` GitHub release, at `~/bin/render.exe` (on PATH).
- Login is a browser approval by the owner (`render login` prints a device code; Claude never handles credentials). **The approval page authorizes one workspace:** the first login got "IBM's workspace", so the CLI couldn't see budbyte-api. Fix: `render logout`, `render login`, approve with **IBM_Space** chosen, then `render workspace set tea-d4dmm38dl3ps73e7uut0`.
- The CLI can't create services or blueprints (only `blueprints validate`). The blueprint was created in the dashboard via the top bar **+ New > Blueprint** (a project's "add service" page has no Blueprint card).
- Useful: `render services -o json`, `render deploys list <srv-id> -o json`, `render logs --resources <srv-id> --limit 50 -o text`, `render blueprints validate infra/render.yaml`.
