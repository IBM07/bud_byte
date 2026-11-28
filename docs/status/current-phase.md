# Current phase

**Now: between phases.** Phase 5 (UI) is merged. **Phase 2 (auth, LLM gateway, chat) is next** and is unblocked: every key it needs is in `.env` and verified. It starts on the user's "start Phase 2".

## Phase map
| # | Phase | Status |
|---|---|---|
| 1 | Foundations | **Code done and merged** (PR #1, #2). **api live on Render 2026-11-29** (`/readyz` all ok, prod webhook set). Telegram pong confirmed. **Web live on Vercel** (https://budbyte.vercel.app, `/status` all systems go). Open: `BUDBYTE_WEB_ORIGIN` on Render, auto-deploy proof. Full audit: [phase-1-audit.md](phase-1-audit.md) |
| 2 | Auth, LLM gateway, chat | **Next.** All inputs ready (Neon, Upstash Redis, Groq, Gemini, Telegram) |
| 3 | Memory | Not started (after 2) |
| 4 | Commitments and nudges | Not started (after 3) |
| 5 | Design system and app UI | **Merged** (PR #4, 2026-11-28) on mock data. Open: ticket 14 quality pass |
| 6 | Desktop daemon | Not started |
| 7 | Self-improving loop and hardening | Not started |
| 8 | Beta and launch | Not started |

## Why the order changed
On 2026-11-17 the user had no accounts or keys yet, so Phase 5 (UI on typed mock data in `apps/web/src/lib/data/`) was built before Phases 2-4. The mocks are swapped for real API calls screen by screen as the backend lands.

## Phase 5 tickets
`.scratch/phase-5-ui/issues/`: 01-13 and 15 done; **14 quality pass open** (axe, Lighthouse, Vitest, board auto-scroll, hydration helper). Timing (now or Phase 8) is the user's call.

## Small merges between phases
- PR #5 (2026-11-29): configurable worker idle wait (`BUDBYTE_WORKER_BLOCK_SECONDS`, default 25) so a 24/7 worker fits Upstash's free tier.
- PR #6 (2026-11-29): Phase 1 audit, status refresh, hosting moves to Render.
- PR #7 (2026-11-29): in-process worker (`BUDBYTE_INPROCESS_WORKER`), supervised, in `/readyz`; Sentry never sends frame locals.
- PR #8 (2026-11-29): production shares the dev Redis for now.
- Render deploy (2026-11-29): see [deploy-log-2026-11-29.md](deploy-log-2026-11-29.md).
