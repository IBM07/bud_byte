# Phase 1 Foundations: completion audit

Audited 2026-11-29 against the approved plan (§10 roadmap, Phase 1 row). Each line says done or not, and the evidence.

## Verdict
**Code: done and merged** (PR #1 `b7dbeba` 2026-11-15, review fixes PR #2 `01b4bd8` 2026-11-21; CI green on `main`).
**Update 2026-11-29: api live on Render** (see [deploy-log-2026-11-29.md](deploy-log-2026-11-29.md)); Vercel live too (https://budbyte.vercel.app). Original note: **Live deploy: not done.** Three of the four exit criteria need the app hosted (now **Render** + Vercel; Northflank was dropped 2026-11-29 because it requires a card), and those accounts don't exist yet. Phase 1 is therefore **code-complete, deploy-pending**. Phase 2 can start in parallel: nothing in it depends on hosting until its own exit check.

## Exit criteria
| Criterion | Status | Evidence / what's missing |
|---|---|---|
| Telegram message -> worker replies "pong + DB time" | **Done** (**confirmed 2026-11-29 03:37 IST**: `/start` + 4 messages to @prod_budbyte_bot, 5 `pong 🏓 DB time: …` replies, each within seconds) | Code path exists and is unit-tested (`test_queue_worker.py`: pong with DB time, pong when DB is down). Needs a public api URL for the Telegram webhook (Render). |
| Vercel page shows api health | **Done** 2026-11-29 | https://budbyte.vercel.app/status shows "All systems go"; `/api/readyz` through the Vercel rewrite returns database, redis, worker ok. |
| Green CI auto-deploys | **Pending: Render proof** | CI is green on `main`. Completion condition: a push to `main` deploys on Render only after CI went green (`autoDeployTrigger: checksPass`). Vercel is **not** required to wait for CI (accepted exception: it builds every push to `main`, and `main` only receives PRs that passed CI; see known issues). |
| Playwright smoke passes | **Done** | Passes in CI on every PR and on `main`. |

## Deliverables
| Deliverable | Status | Evidence |
|---|---|---|
| Monorepo scaffold, uv / pnpm / just | Done | Tickets 01; `just check` green 2026-11-29 |
| CI (GitHub Actions) | Done | Ticket 08; green on `main` after PR #5 |
| `.coderabbit.yaml` | Done | Ticket 09; CodeRabbit reviewed PRs #1-#5 |
| Dockerfile (+ compose) | Done | Ticket 07; image builds in CI (no Docker on the dev PC) |
| FastAPI `/healthz` `/readyz` | Done | Ticket 02; run locally 2026-11-29: `/healthz` 200, `/readyz` redis ok (database: see known issue "readyz times out from the dev PC") |
| Alembic baseline + advisory lock | Done | Ticket 04; **ran against real Neon 2026-11-29** (`migrations.done` on api boot) |
| API client codegen | Done | Ticket 06; drift check in CI |
| Telegram webhook + worker + Redis lanes | Done (code) | Ticket 03; worker ran live against Upstash 2026-11-28 |
| Neon Postgres + pgvector | **Done** | `docs/services/neon.md`, verified 2026-11-21; migrations applied 2026-11-29 |
| Redis | **Done for dev (changed)** | Plan said Northflank Redis addon; dev now uses **Upstash free** (us-east-1), verified PING/SET/GET 2026-11-28. Production shares this database for now (decided 2026-11-29); a new Upstash account before real users. `docs/services/upstash.md` |
| Backend hosting (api + worker + 2 crons) | **Done 2026-11-29 on Render** (crons not scheduled yet, still no-ops) | https://budbyte-api.onrender.com, `/readyz` all ok. Background: Northflank requires a payment method (seen 2026-11-29), so hosting moves to **Render free** (ADR 0001 fallback): one web service with the worker in-process (`BUDBYTE_INPROCESS_WORKER`), crons as scheduled GitHub Actions. `docs/services/render.md` |
| Vercel web | **Done 2026-11-29** | Project `budbyte`, root `apps/web`, Node 22, https://budbyte.vercel.app. `docs/services/vercel.md` |
| Sentry | **Code done, account not** | Init + token scrubbing in code and tested; `BUDBYTE_SENTRY_DSN` empty |
| Langfuse | **Deferred to Phase 2** | Wired together with the LLM gateway (Phase 1 retro carry-over) |
| ADRs (0001 hosting, 0002 LLM gateway, 0003 monorepo + tooling) | Done | `docs/adr/` |
| Providers fixed in CLAUDE.md | Done | CLAUDE.md "LLMs" line |
| Deploy runbook | Done | `docs/runbooks/deploy.md` |
| Phase 1 retro | Done | `docs/retros/01-phase-1-foundations.md` |

## Spikes
| Spike | Status | Result |
|---|---|---|
| Telegram echo | Code done, live run pending | Same as the "pong" exit criterion: needs a public URL |
| Tauri + Python sidecar hello | Desk check done | Feasible; the real hello-world build moved to the start of Phase 6 |
| fastembed RAM | Measured **locally**, not on the host | `docs/spikes/phase-1-spikes.md` §1; re-measure on Render (512 MB free instance) before Phase 3 |
| Free magic-link email path | Done (research) | Brevo free chosen; needs a free domain (user, pending) |
| Northflank Redis addon | Done (research) | Superseded by Upstash; Northflank dropped (card required) |

## Keys and accounts checked 2026-11-28/29 (no values recorded)
| Item | Result |
|---|---|
| Neon | Connects; migrations applied |
| Upstash Redis | PING / SET / GET ok |
| Groq key | Models API HTTP 200 |
| Gemini key | Models API HTTP 200 |
| Telegram dev bot token, webhook + path secrets, bot username, admin id | Set in `.env` |
| Render, Vercel | Set up and live 2026-11-29 |
| Sentry DSN, Langfuse keys, Brevo | Not set yet (optional or later phases) |

## What closes Phase 1 for good
1. ~~In-process worker flag (PR #7); Render sign-up and blueprint~~ **done 2026-11-29.**
2. ~~Set the Telegram webhook~~ done 2026-11-29 (prod bot). Pong **confirmed 2026-11-29 03:37 IST**: `/start` + 4 messages to @prod_budbyte_bot, 5 `pong 🏓 DB time: …` replies, each within seconds.
3. ~~Vercel~~ done 2026-11-29 by Claude via the Vercel CLI; `/status` shows "All systems go".
4. Prove "green CI auto-deploys": push a commit to `main` and record that the Render deploy started only after CI went green (`autoDeployTrigger: checksPass`). **Vercel is not CI-gated**: it builds every push to `main` at once (see known issues); accepted because `main` only receives PRs that passed CI.
5. Optional: Sentry DSN (send a test error).
These can happen at any point; the code doesn't change.
