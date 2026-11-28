# Render (backend hosting)

**Status: not started.** Chosen 2026-11-29 after Northflank turned out to need a card.

Hosts the FastAPI api as **one free web service** from `infra/render.yaml` (Docker, `infra/Dockerfile`). The worker loop runs inside the api process (`BUDBYTE_INPROCESS_WORKER=true`, added in PR #7; don't deploy before it is merged). The two cron jobs are still no-ops, so there are **no scheduled workflows yet**; they become scheduled GitHub Actions when they get real work (Phases 3 and 7). Redis: Upstash. Database: Neon.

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

## To record here when done
- Service name and the `*.onrender.com` URL (not a secret), region.
- Env var names set (never values).
- `/readyz` result, Telegram "pong" result.
