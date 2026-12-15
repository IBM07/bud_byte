# Deploy runbook (Phase 1 skeleton)

Everything here is free and needs no card (Northflank turned out to need one and was dropped; the backend is on Render). **Steps marked 👤 need you**, because they involve account sign-ups, logins, secrets or pushing. Claude never types credentials or pushes.

## 0. GitHub repo 👤
1. Create a **public** repo `IBM07/bud_byte`. Public matters: it keeps Actions and CodeRabbit free.
   - Done 2026-11-15: the repo exists and `origin` points at it.
2. Push yourself: `git push -u origin main` and `git push -u origin feat/phase-1-foundations`.
3. Install the **CodeRabbit** GitHub App on the repo (https://coderabbit.ai, sign in with GitHub as IBM07). It reads `.coderabbit.yaml` automatically.
4. Open a PR from `feat/phase-1-foundations` to `main`. CI and CodeRabbit run on it.

## 1. Telegram bot 👤
1. In Telegram, message **@BotFather**, send `/newbot`, and name it `BudByte` with a username like `budbyte_bot`. Create a second bot for dev, e.g. `budbyte_dev_bot`.
2. Keep each token secret. Generate the two webhook secrets:
   `python -c "import secrets;print(secrets.token_urlsafe(32))"` (run it twice)

## 2. Neon (Postgres + pgvector) 👤
1. Sign up at https://neon.tech (no card) and create project `budbyte` (Postgres 17, the region closest to you).
2. Copy the **pooled** connection string; it has `-pooler` in the host. That's `BUDBYTE_DATABASE_URL`. The `production` branch's URL goes in `.env.prod` and Render only. Local `.env` must use a separate `dev` branch, because the api migrates whatever database it boots against (how to create it: `docs/services/neon.md`, Dev branch).
3. Nothing else is needed. The api runs migrations on boot, which enables `vector` and `pgcrypto`.

## 3. Render (api with the in-process worker) 👤 then Claude
**Done 2026-11-29** (details and the two env vars still to add: `docs/services/render.md`). Notes from doing it: use the top bar **+ New > Blueprint**; approve the Render CLI login for the workspace that holds the service (IBM_Space).

Northflank was dropped on 2026-11-29 (its create-service form requires a card). The api runs on **Render free** from the blueprint `infra/render.yaml`: one Docker web service in Virginia (near Neon and Upstash), with the worker loop in-process (`BUDBYTE_INPROCESS_WORKER=true`, PR #7). Details and limits: `docs/services/render.md`.
1. Sign up at https://render.com with **GitHub** (Hobby, free). If it asks for a card, stop: same no-card rule.
2. **New > Blueprint**, pick the repo `IBM07/bud_byte`, branch `main`. Render reads `infra/render.yaml`.
3. Render asks for each variable marked `sync: false`. Paste the values from your local `.env.prod` (gitignored; Claude generated its secrets). Never paste them in chat.
4. Apply. The first Docker build takes a few minutes. Copy the service URL (`https://budbyte-api-xxxx.onrender.com`).
5. Check `https://<api-domain>/readyz` returns `{"status":"ok"}` with database and redis `ok`.
6. **Auto-deploy only after green CI:** the blueprint sets `autoDeployTrigger: checksPass`. Confirm under the service's Settings > Build & Deploy that Auto-Deploy says "After CI checks pass".
7. **Cron jobs:** none yet. `budbyte-cron nightly|maint` are still no-ops; when they get real work (Phases 3 and 7) they become scheduled GitHub Actions calling authenticated endpoints.
8. **Free-plan behaviour:** the service sleeps after 15 min without traffic; the next request wakes it (~30-60 s). Queued jobs wait in Redis and run on wake.

Redis is **Upstash** (`docs/services/upstash.md`). **For now production shares the dev database `budbyte-dev`** (decided 2026-11-29), so don't run a local worker while production is live. Before real users: new Upstash account and database, then switch `BUDBYTE_REDIS_URL` on Render (steps in `docs/services/upstash.md`).

## 4. Point Telegram at the api
**Done 2026-11-29** for @prod_budbyte_bot.

Run this locally with the production values loaded (Claude can run it; the token is read from `.env.prod`, never printed):
```
uv run --env-file .env.prod budbyte-set-webhook https://<api-domain>
```
Then message the production bot. You should get **`pong 🏓 DB time: …`** (the first reply can take ~60 s while the service wakes).

## 5. Observability 👤
- **Sentry:** https://sentry.io, Developer plan (free). Create a Python project and put its DSN in `BUDBYTE_SENTRY_DSN`.
- **Langfuse:** https://cloud.langfuse.com, Hobby (no card). Keys are used from Phase 2, when the LLM gateway lands.

## 6. Vercel (web) 👤
**Done 2026-11-29** by Claude with the Vercel CLI (`docs/services/vercel.md` has the exact API calls). Manual steps kept below for reference.

**Done 2026-11-29** by Claude with the Vercel CLI (`docs/services/vercel.md` has the exact API calls). Manual steps kept below for reference.

1. Sign up at https://vercel.com (Hobby) with GitHub and import the repo.
2. Set **Root Directory** to `apps/web`. Vercel detects the pnpm workspace.
3. Add env var `API_BASE_URL=https://<api-domain>`.
4. Deploy. The `/status` page should show **"All systems go"**, with database and redis both `ok`.
5. Confirm Vercel's Git integration waits for GitHub checks (Settings > Git); push a commit to `main` and check the deploy starts only after CI is green.

## 7. Email domain for magic links (needed before Phase 2's email login) 👤
Pick one free option for SPF and DKIM:
- an `is-a.dev` subdomain (GitHub PR)
- an `eu.org` domain (slow approval)

Then create a Brevo free account (no card) and verify the domain. See `docs/spikes/phase-1-spikes.md` §2.

## Releasing a change that needs new env vars or a migration 👤
Autodeploy runs migrations on boot as soon as the merge's CI is green, so set the env vars first.
1. **Before merging**, set the new variables on Render (Environment tab) from `.env.prod`. For Phase 3 memory: `BUDBYTE_CLOUDFLARE_ACCOUNT_ID` and `BUDBYTE_CLOUDFLARE_API_TOKEN` (setup: `docs/services/cloudflare.md`). `BUDBYTE_EMBED_PROVIDER=cloudflare` comes from `infra/render.yaml`; check it is not `fake` (production refuses `fake`).
2. Boot the api locally against the Neon dev branch (print only the host and confirm it is dev), confirm `migrations.done` in the logs and `SELECT extversion FROM pg_extension WHERE extname='vector'` is 0.7 or higher, then run the battle test (spec §6.3).
3. Merge. Watch the Render deploy logs for `migrations.done` (Phase 3 runs migration 0003: the memory, episode and profile tables), then check `/readyz` is ok and the RSS in Render's metrics stays well under 512 MB.
4. Smoke test on the prod bot (for memory: tell it a fact, then ask for it in a new message).

## Rollback
- **Render:** in the service's Events/Deploys list, pick the previous successful deploy and choose **Rollback**.
- **Vercel:** use "Promote" on the previous deployment.
- **Migrations** are expand-then-contract, so the previous image keeps working against the newer schema.
