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
| Project id | `morning-river-09870491` (owner's Neon account) |
| Branches | `production` (`br-sparkling-scene-bbdkq17v`, default, host `ep-young-wave-…`): `.env.prod` and Render. `dev` (`br-rough-silence-bb8rgm4d`, host `ep-long-recipe-…`, created 2026-12-12 from `production`): `.env`. |
| Where the URL lives | `.env` as `BUDBYTE_DATABASE_URL` (dev branch, gitignored). `.env.prod` (gitignored) and the Render service environment hold the production branch. Never in code, logs or docs. |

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

## Dev branch (2026-12-12)
Local work uses the `dev` branch, so a local api boot can no longer migrate production (the cause of the 2026-12-11 outage, see `docs/status/deploy-log-2026-12-12.md`).
- It started as a full copy of `production`. That's fine only while the only data is the owner's. **Before the first real user**, replace it so it holds no production rows: a schema-only branch (or a separate project), then check it has no user rows.
  - A schema-only branch has an empty Alembic version table, so the next boot would try to recreate existing tables. Stamp it first with the revision its copied schema is actually at, not `head`, so any newer migration still runs on the next boot. Read production's `select version_num from alembic_version` right before creating the branch, and make sure no deploy runs in between (production migrates on boot); if unsure, recreate the branch and read again.
  - There is no `alembic.ini`; the config comes from `budbyte_api.migrate.alembic_config()`, and the migrations' standalone mode reads `BUDBYTE_DATABASE_URL`. With `.env` pointing at dev: `uv run --env-file .env --project services/api python -c "from alembic import command; from budbyte_api.migrate import alembic_config; command.stamp(alembic_config(), '<revision>')"`. Not run yet; try it once and fix this line if it fails.
- Its compute scales to zero when idle and shares the free plan's compute hours.
- Neon CLI: `npx neonctl@latest` (no global install); sign in with `npx neonctl auth` in a browser already signed in to the owner's Neon account. List: `npx neonctl branches list --project-id morning-river-09870491`.
- Reset dev to a fresh copy of production: `npx neonctl branches reset dev --parent --project-id morning-river-09870491` (destroys dev's own changes; ask the owner first). It copies production's current rows, so once real users exist don't use it: recreate dev schema-only as above.
- Create it (fresh setup): `npx neonctl branches create --project-id morning-river-09870491 --name dev --parent production` (full copy; for schema-only see above).
- Get its URL without printing it: `npx neonctl connection-string dev --project-id morning-river-09870491 --pooled > <file>`, where `<file>` is outside the repo (e.g. a temp folder), never a repo path. The owner pastes it into `.env`, then delete the file.
- Check which branch a local boot will use by printing only the host: `ep-long-recipe-…` is dev, `ep-young-wave-…` is production. Check the value the api will actually load, not just the file: a `BUDBYTE_DATABASE_URL` exported in the shell overrides `.env`, so make sure none is set (or that it is the dev one).
