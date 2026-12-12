# Current phase

**Now: Phase 2 (auth, LLM gateway, chat), in progress** on branch `feat/phase-2-auth-gateway-chat`: built, battle-tested and reviewed (2026-12-05); next are a hand test of the new sign-in, the PR and the deploy. Spec: [../../.scratch/phase-2-auth-gateway-chat/spec.md](../../.scratch/phase-2-auth-gateway-chat/spec.md). Tickets: `.scratch/phase-2-auth-gateway-chat/issues/`. Order of work: [next-up.md](next-up.md).

## Phase map
| # | Phase | Status |
|---|---|---|
| 1 | Foundations | **Done 2026-11-29**: [phase-1-audit.md](phase-1-audit.md) |
| 2 | Auth, LLM gateway, chat | **In progress** (code complete and reviewed; PR and deploy left). Owner inputs: [blocked-on-user.md](blocked-on-user.md) |
| 3 | Memory | Not started (after 2) |
| 4 | Commitments and nudges | Not started (after 3) |
| 5 | Design system and app UI | **Merged** (PR #4, 2026-11-28) on mock data. Open: ticket 14 quality pass |
| 6 | Desktop daemon | Not started |
| 7 | Self-improving loop and hardening | Not started |
| 8 | Beta and launch | Not started |

Where things run: [../services/README.md](../services/README.md). What landed when: [changelog.md](changelog.md).

## Why the order changed
On 2026-11-17 the user had no accounts or keys yet, so Phase 5 (UI on typed mock data in `apps/web/src/lib/data/`) was built before Phases 2-4. The mocks are swapped for real API calls screen by screen as the backend lands.

## Phase 5 tickets
`.scratch/phase-5-ui/issues/`: 01-13 and 15 done; **14 quality pass open** (axe, Lighthouse, Vitest, board auto-scroll, hydration helper). Timing (now or Phase 8) is the user's call.
