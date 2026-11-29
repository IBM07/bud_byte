# Deploy log: getting the backend live (2026-11-28 to 2026-11-29)

**Snapshot, not kept up to date.** Current facts live in `docs/services/` and the status pages (see `docs/status/README.md`). This file records what was done in this stretch, so nothing is forgotten. No secrets here: values live in `.env` (dev) and `.env.prod` (production), both gitignored.

## Where things stand
- **Backend live:** https://budbyte-api.onrender.com (Render, workspace IBM_Space, service `budbyte-api`, free, Virginia). `/readyz`: database ok, redis ok, worker ok.
- **Telegram:** @prod_budbyte_bot's webhook points at Render; pong **confirmed 2026-11-29 03:37 IST**: `/start` + 4 messages to @prod_budbyte_bot, 5 `pong 🏓 DB time: …` replies, each within seconds.
- **Web app live:** https://budbyte.vercel.app (Vercel project `budbyte`, root `apps/web`, Node 22). `/status` shows "All systems go". Details: `docs/services/vercel.md`.

## Still to do
1. ~~Owner messages @prod_budbyte_bot~~ done: pong **confirmed 2026-11-29 03:37 IST**: `/start` + 4 messages to @prod_budbyte_bot, 5 `pong 🏓 DB time: …` replies, each within seconds.
2. ~~Vercel~~ done 2026-11-29 via the Vercel CLI (https://budbyte.vercel.app).
3. **Two env vars on Render** (budbyte-api > Environment), and the same in `.env.prod`:
   - ~~`BUDBYTE_WEB_ORIGIN`~~ set to `https://budbyte.vercel.app` by the owner (2026-11-29). No code reads it yet; Phase 2 sign-in will.
   - `BUDBYTE_SENTRY_DSN`: add once a Sentry Python project exists (optional).
4. Prove "green CI auto-deploys": push to `main`; Render (`checksPass`) must deploy only after CI is green.
5. Before real users: move production Redis to a **new Upstash account** (`docs/services/upstash.md`). Consider a separate production Neon database too.
6. Phase 2 starts **only on the owner's explicit go-ahead** ("start Phase 2"). Items 4 and 5 don't block it; item 5 must be done before real users. Ticket 14 timing is still the owner's call.

## Standing rules learned here
- **While production is live, nothing BudByte runs on the dev PC against Telegram or the queue:** no local worker, no dev bot webhook to a local api. Dev and production share one Redis.
- **Claude says so before running anything against the owner's real Upstash, Neon or Telegram.** Verification runs had used ~50 Upstash commands, which surprised the owner.
- Never print secrets. Check them masked (e.g. `rediss://default:****@host`) or by calling an API (`getMe`) without echoing the value.
- Free tier only, no card. Northflank was dropped because its create-service form required one.

## Inputs set up (owner did the signups; Claude verified)
| Service | What | Verified |
|---|---|---|
| Neon | Pooled Postgres URL in `.env` (also used by production for now) | Migrations applied; api boots |
| Groq | API key | Models API 200 |
| Gemini | API key (`AQ.` format, sent as `x-goog-api-key`) | Models API 200 |
| Upstash | Database `budbyte-dev` (us-east-1, free, TLS), host `smiling-squid-227590.upstash.io` | PING/SET/GET; live worker run |
| Telegram | Dev bot `budbyte_dev_bot` (`.env`), prod bot `prod_budbyte_bot` (`.env.prod`), admin id | `getMe` on the prod token = prod_budbyte_bot |
| Render | Owner's account, workspace IBM_Space | CLI logged in; service live |

## Code merged
| PR | Commit | What |
|---|---|---|
| #5 | `3ff16a5` | Worker idle wait configurable (`BUDBYTE_WORKER_BLOCK_SECONDS`, default 25, max 25). A 2 s wait would use ~1.3M Upstash commands a month (free limit 500k); 25 s is ~105k. Socket timeout derived (wait + 10 s); the URL can't override it. Stop interrupts the wait; a job taken after stop goes back to the front. |
| #6 | `ff7d528` | Docs: Phase 1 audit, status refresh, Render runbook, service pages. |
| #7 | `83df44d` | `BUDBYTE_INPROCESS_WORKER`: the api runs the worker itself (Render free has no background workers). Supervised with restart backoff 1 s to 30 s; `/readyz` has a `worker` check; shutdown gives a running job 20 s, then cancels with a further 5 s bound; a cancelled job is handed back to its lane and logged first (`worker.job_returning`). Sentry `include_local_variables=False`, so a crash can't send the database URL. |
| #8 | `8d4d872` | Docs: production shares the dev Redis for now, plus the caveats. |

Review bots (CodeRabbit, Sourcery) raised about 20 points across #5 to #8. Each was triaged in a PR comment: fixed, outdated, or declined with a reason.

## Decisions (also in [decisions.md](decisions.md))
- Backend host: **Render free** instead of Northflank (card required).
- Redis: Upstash. **Production shares `budbyte-dev` for now**; a new account before real users.
- Render: `BUDBYTE_WEB_ORIGIN` starts as a placeholder; Sentry stays off until set up.
- Crons stay no-ops; they become scheduled GitHub Actions in Phases 3 and 7.

## Render setup, step by step (what actually happened)
1. Sign-up with GitHub (no card asked).
2. Claude installed the Render CLI (v2.39.0, `~/bin/render.exe`) and the Upstash CLI (1.8.0). Both were owner-approved. The Upstash CLI is not logged in; it's no longer needed after the shared-Redis decision.
3. The first CLI login authorized "IBM's workspace" (FinTrack). The owner created the service in **IBM_Space**, so the CLI couldn't see it. Fixed with `render logout`, then `render login` approved for IBM_Space.
4. The Blueprint lives in the top bar **+ New > Blueprint**; a project's "add service" page has no Blueprint card. Blueprint `budbyte`, branch `main`, path `infra/render.yaml`.
5. The owner pasted the secret values from `.env.prod`, leaving the Sentry DSN empty and the web origin as a placeholder.
6. First deploy of `8d4d872` went live in ~45 s. Logs: migrations done, `environment=production`, `inprocess_worker=true`, worker at 25 s.
7. Claude set the prod webhook: `uv run --env-file .env.prod budbyte-set-webhook https://budbyte-api.onrender.com`. `getWebhookInfo` is clean.

IDs: service `srv-dc5m9hs9v7es73b4f8dg`, blueprint `exs-dc5lujui0phs73e8kotg`, first deploy `dep-dc5m9ic9v7es73b4f9o0`, workspace `tea-d4dmm38dl3ps73e7uut0`.

## Gotchas worth remembering
- `/readyz` says `database: timeout` when the api runs on the dev PC: network distance to Neon US East (fresh connection ~4.6 s versus a 2 s check). It's fine on Render.
- fakeredis keeps a cancelled BLPOP alive; real Redis doesn't. Tests assert on the cancelled task instead.
- gitleaks-action can fail with "missing gitleaks license" when GitHub's API hiccups: re-run the job.
- `just check` rewrites `packages/api-client/src/schema.d.ts` line endings on Windows. Run `git checkout -- packages/api-client/src/schema.d.ts` afterwards.
- The api runs with `uvicorn --factory budbyte_api.main:app_factory` or `budbyte-api`, not `main:app`.
- A Sentry test that captures real events must build any fake secret at runtime: Sentry also sends source-code lines.
- Render's 750 free hours are per workspace; IBM_Space also has a suspended `finance-tracker-api`.
