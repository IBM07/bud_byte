# Current phase

**Now: between phases.** Phase 5 (UI) is merged. **Phase 2 (auth, LLM gateway, chat) is next** and is unblocked: every key it needs is in `.env` and verified. It starts on the user's "start Phase 2".

## Phase map
| # | Phase | Status |
|---|---|---|
| 1 | Foundations | **Code done and merged** (PR #1, #2). **Live deploy pending** (Northflank + Vercel accounts). Full audit: [phase-1-audit.md](phase-1-audit.md) |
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
