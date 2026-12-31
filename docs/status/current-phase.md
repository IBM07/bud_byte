# Current phase

**Now: Phase 6, control your PC from Telegram (started 2026-12-31): [spec](../../.scratch/phase-6-desktop/spec.md), [plan for PR A](../../.scratch/phase-6-desktop/plan-pr-a.md).** Phases 3 and 4 are live and closed (2026-12-30). Round 3 of the live fixes is live since 2026-12-31 (PR #25): [plan](../../.scratch/live-fixes-3/plan.md).  Phase 4 spec and tickets: [../../.scratch/phase-4-commitments/spec.md](../../.scratch/phase-4-commitments/spec.md). Phase 3 (memory) is live: PR #19 (2026-12-16) and the ambient recall reranker, PR #20 ([ADR 0008](../adr/0008-ambient-recall-reranker.md)). How memory works: [../memory/README.md](../memory/README.md).

## Phase map
| # | Phase | Status |
|---|---|---|
| 1 | Foundations | **Done 2026-11-29**: [phase-1-audit.md](phase-1-audit.md) |
| 2 | Auth, LLM gateway, chat | **Done 2026-12-12**: [deploy log](deploy-log-2026-12-12.md) |
| 3 | Memory | **Done, live 2026-12-16** (PR #19, PR #20): [retro](../retros/04-phase-3-memory.md) |
| 4 | Commitments and nudges | **Done, live 2026-12-28** (PR #21): [retro](../retros/05-phase-4-commitments-nudges.md). Live issues: [../open-work/production-issues.md](../open-work/production-issues.md) |
| 5 | Design system and app UI | **Merged** (PR #4, 2026-11-28) on mock data. Open: ticket 14 quality pass |
| 6 | Desktop daemon | **In progress**: PR A (connect and approve) is built, not merged: draft PR #28. Left: [../open-work/05-phase-6-desktop.md](../open-work/05-phase-6-desktop.md) |
| 7 | Self-improving loop and hardening | Not started |
| 8 | Beta and launch | Not started |
| - | Landing page 3D story (side track) | **Done and live 2026-12-12** (PR #13): [../frontend/landing.md](../frontend/landing.md). Polish leftovers in [known-issues.md](known-issues.md) |

Where things run: [../services/README.md](../services/README.md). What landed when: [changelog.md](changelog.md).

## Why the order changed
On 2026-11-17 the user had no accounts or keys yet, so Phase 5 (UI on typed mock data in `apps/web/src/lib/data/`) was built before Phases 2-4. The mocks are swapped for real API calls screen by screen as the backend lands.

## Phase 5 tickets
`.scratch/phase-5-ui/issues/`: 01-13 and 15 done; **14 quality pass open** (axe, Lighthouse, Vitest). Timing (now or Phase 8) is the user's call.
