# Current phase

**Now: Phase 4 (commitments and nudges), in progress since 2026-12-27.** Spec and tickets: [../../.scratch/phase-4-commitments/spec.md](../../.scratch/phase-4-commitments/spec.md). Phase 3 (memory) is live: PR #19 (2026-12-16) and the ambient recall reranker, PR #20 ([ADR 0008](../adr/0008-ambient-recall-reranker.md)). Phase 3 follow-ups are parked (skipped reviews, smoke test, retro): ticket [12](../../.scratch/phase-3-memory/issues/12-ambient-followups.md). How memory works: [../memory/README.md](../memory/README.md).

## Phase map
| # | Phase | Status |
|---|---|---|
| 1 | Foundations | **Done 2026-11-29**: [phase-1-audit.md](phase-1-audit.md) |
| 2 | Auth, LLM gateway, chat | **Done 2026-12-12**: [deploy log](deploy-log-2026-12-12.md) |
| 3 | Memory | **Live 2026-12-16** (PR #19, PR #20); follow-ups parked in ticket 12 |
| 4 | Commitments and nudges | **Built, not merged or deployed**: T0 to T10 done; T11 (evals) waits for missing recordings; T12 waits for the owner's battle test. What is left: [../open-work/01-finish-phase-4.md](../open-work/01-finish-phase-4.md) ([../commitments/README.md](../commitments/README.md)) |
| 5 | Design system and app UI | **Merged** (PR #4, 2026-11-28) on mock data. Open: ticket 14 quality pass |
| 6 | Desktop daemon | Not started |
| 7 | Self-improving loop and hardening | Not started |
| 8 | Beta and launch | Not started |
| - | Landing page 3D story (side track) | **Done and live 2026-12-12** (PR #13): [../frontend/landing.md](../frontend/landing.md). Polish leftovers in [known-issues.md](known-issues.md) |

Where things run: [../services/README.md](../services/README.md). What landed when: [changelog.md](changelog.md).

## Why the order changed
On 2026-11-17 the user had no accounts or keys yet, so Phase 5 (UI on typed mock data in `apps/web/src/lib/data/`) was built before Phases 2-4. The mocks are swapped for real API calls screen by screen as the backend lands.

## Phase 5 tickets
`.scratch/phase-5-ui/issues/`: 01-13 and 15 done; **14 quality pass open** (axe, Lighthouse, Vitest, board auto-scroll, hydration helper). Timing (now or Phase 8) is the user's call.
