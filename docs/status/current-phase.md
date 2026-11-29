# Current phase

**Now: between phases.** Phase 1 closed 2026-11-29. **Phase 2 (auth, LLM gateway, chat) is next**, unblocked, and starts **only on the owner's explicit go-ahead** ("start Phase 2").

## Phase map
| # | Phase | Status |
|---|---|---|
| 1 | Foundations | **Done 2026-11-29**: [phase-1-audit.md](phase-1-audit.md) |
| 2 | Auth, LLM gateway, chat | **Next**, waiting for the go-ahead. Inputs ready: [blocked-on-user.md](blocked-on-user.md) |
| 3 | Memory | Not started (after 2) |
| 4 | Commitments and nudges | Not started (after 3) |
| 5 | Design system and app UI | **Merged** (PR #4, 2026-11-28) on mock data. Ticket 14 quality pass done 2026-11-29 (PR #11); /today Lighthouse Performance 92 accepted until Phase 2 |
| 6 | Desktop daemon | Not started |
| 7 | Self-improving loop and hardening | Not started |
| 8 | Beta and launch | Not started |

Where things run: [../services/README.md](../services/README.md). What landed when: [changelog.md](changelog.md).

## Why the order changed
On 2026-11-17 the user had no accounts or keys yet, so Phase 5 (UI on typed mock data in `apps/web/src/lib/data/`) was built before Phases 2-4. The mocks are swapped for real API calls screen by screen as the backend lands.

## Phase 5 tickets
`.scratch/phase-5-ui/issues/`: all done; 14 (quality pass) is done; /today's Lighthouse re-measure moved to phase 2 ticket 03.
