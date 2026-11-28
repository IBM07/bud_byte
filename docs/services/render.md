# Render (backend hosting)

**Status: not started.** Chosen 2026-11-29 after Northflank turned out to need a card.

Hosts the FastAPI api as **one free web service** from `infra/render.yaml` (Docker, `infra/Dockerfile`). The worker loop runs inside the api process (`BUDBYTE_INPROCESS_WORKER=true`). The two cron jobs run as scheduled GitHub Actions. Redis: Upstash. Database: Neon.

## Free plan limits to remember
- Sleeps after 15 min without traffic; the next request wakes it (~30-60 s). Telegram retries webhooks, and the api dedupes updates.
- 750 instance hours a month per workspace (enough for one always-on service).
- 512 MB RAM. Re-check fastembed's RAM here before Phase 3.
- No free background workers or cron jobs, hence the in-process worker and GitHub Actions.
- If Render asks for a card during sign-up (it sometimes does as an anti-fraud check), stop: same rule as Northflank.

## To record here when done
- Service name and the `*.onrender.com` URL (not a secret), region.
- Env var names set (never values).
- `/readyz` result, Telegram "pong" result.
