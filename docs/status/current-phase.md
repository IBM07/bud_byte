# Current phase

**Now: Phase 5, Design system and app UI (pulled forward).** Branch `feat/phase-5-ui`, started 2026-11-17.

## Why the order changed
On 2026-11-17 the user was too busy to create accounts or API keys. Phases 2 to 4 (auth, LLM gateway, memory, nudges) need those keys to run for real, so we build the UI first. Every screen runs on **typed mock data** behind one data layer (`apps/web/src/lib/data/`). When the backend phases land, the mocks are swapped for real API calls and the screens stay the same.

## Phase map
| # | Phase | Status |
|---|---|---|
| 1 | Foundations | Code done, CI green on PR #1. Not merged yet. Live deploy waits on accounts. |
| 2 | Auth, LLM gateway, chat | **Paused.** Needs Groq/Gemini keys, Neon, Northflank. |
| 3 | Memory | Not started (after 2) |
| 4 | Commitments and nudges | Not started (after 3) |
| 5 | Design system and app UI | **In progress** (mock data) |
| 6 | Desktop daemon | Not started |
| 7 | Self-improving loop and hardening | Not started |
| 8 | Beta and launch | Not started |

## Phase 5 progress
Tickets: `.scratch/phase-5-ui/issues/`. Spec: `.scratch/phase-5-ui/spec.md`.

| Ticket | Status |
|---|---|
| 01 Design system and tokens | **done** |
| 02 UI foundation (deps, primitives, theme, motion) | **done** |
| 03 App shell and navigation | **done** |
| 04 Mock data layer | **done** |
| 05 Today / "Where was I?" (route `/today`) | **done** |
| 06 Chat | **done** |
| 07 Memory browser (route `/memory`) | **done** |
| 08 To-dos board (route `/todos`) | **done** |
| 09 Approvals inbox (route `/approvals`) | **done** |
| 10 Activity log (route `/activity`) | **done** |
| 11 Settings (route `/settings`) | **done** |
| 12 Sign-in and onboarding (routes `/sign-in`, `/onboarding`) | **done** |
| 13 Landing page | next |
| 14 Quality pass (a11y, reduced motion, Lighthouse, screenshots) | open |
