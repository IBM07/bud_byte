# Neon (Postgres + pgvector)

**Status: done and verified 2026-11-21.**

Neon hosts BudByte's database: users, memories (with vector search), to-dos, approvals, the action log and the LangGraph checkpoints. Free plan, no card.

## What we set up
| Item | Value |
|---|---|
| Account | Created by the owner on neon.tech (free plan) |
| Project name | `BudByte` |
| Region | AWS US East 1 (N. Virginia). Chosen to sit near the backend (Render, Virginia) and Upstash (us-east-1), not near the user. |
| Services enabled | Postgres database only. Object storage, Functions, AI gateway, Realtime and Better Auth are **off** on purpose. |
| Database / role | `neondb` / `neondb_owner` (Neon defaults) |
| Connection | **Pooled** endpoint (host contains `-pooler`), `sslmode=require` |
| Where the URL lives | `.env` as `BUDBYTE_DATABASE_URL` (gitignored). Also `.env.prod` (gitignored) and the Render service environment. Never in code, logs or docs. |

## Free plan limits to remember
- 1 GB storage, 10 branches per project, autoscaling up to 2 CU.
- Scales to zero when idle (first request after a pause is slower).
- 100 compute-hours a month. Rule for the code: nothing polls Postgres. The scheduler uses Redis, and the pooled endpoint is always used.
- Plan §1 has an alert at 70% of the compute budget (to build in Phase 7).

## Verification (2026-11-21)
Run by Claude with the same driver the API uses (asyncpg), without printing the secret:
- URL format valid: `postgresql://`, pooled host, database and role present, `sslmode=require`, no stray quotes or spaces.
- Connected successfully. Server reports **PostgreSQL 18.7**.
- Extensions available: **`vector` 0.8.7** and **`pgcrypto` 1.4**. The API's first migration enables both.
- Note: the plan said Postgres 17, but 18 is what Neon's default gave us. Nothing in BudByte depends on a version-17 feature. If a migration ever fails on 18, record it in `docs/status/known-issues.md`.

## What the API does with it
On boot the API runs Alembic migrations under an advisory lock (`CREATE EXTENSION vector, pgcrypto`, then tables). First real boot: **2026-11-29, locally** (`migrations.done`). The baseline migration only enables the `vector` and `pgcrypto` extensions and records Alembic's version table; application tables arrive with Phase 2+ migrations.

## Re-check later
`uv run --project services/api python <script>` with a one-off asyncpg `select version()`. Or `GET /readyz` on the deployed API, which includes `database: ok`.

## If something goes wrong
- Password leaked or pasted somewhere: Neon console, Roles, reset the password, then update `.env`, `.env.prod` and the Render service's Environment tab.
- Connection times out the first time: the database was asleep. Retry once.
- `/readyz` says `database: timeout` when the api runs on the dev PC: usually network distance (see known-issues), but don't assume it. Check with a direct query (Re-check later, above): if that also fails or takes more than ~10 s, look at the Neon console (project suspended, compute limits, outage).
- `too many connections`: make sure the URL is the pooled one.
