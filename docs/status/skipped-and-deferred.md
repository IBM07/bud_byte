# Skipped and deferred

Things left out on purpose. Each says why and when it comes back.

## Deferred
| Item | Why | Comes back |
|---|---|---|
| Phases 2 to 4 (auth, LLM gateway, chat, memory, nudges) | User busy, no API keys or accounts yet (2026-11-17) | After Phase 5, once keys are in `.env` |
| Live deploy (Northflank, Neon, Vercel) | Same: needs accounts | Any time the user creates them |
| Email magic-link login | Needs a sending domain (~1 week, 2026-11-15) | Phase 2, behind a feature flag |
| Real data in the UI | No backend features yet | Mocks swapped per screen as Phases 2 to 4 land |
| At-least-once job queue (BLMOVE + reaper) | Phase 1 retro item, not needed for the skeleton | Phase 2 ticket 01 |
| In-process worker flag (Render fallback) | Only needed if Northflank fails | Phase 2 ticket 02 |
| Teach-once skills | Scope control | v1.1 |
| `packages/ui` shared component package | Only one app uses the UI today | Phase 6 (desktop app) |
| Desktop tray mini-window UI | Needs the Tauri app (Phase 6) | Phase 6 |

## Skipped (not doing)
| Item | Why |
|---|---|
| Cerebras, GitHub Models as LLM providers | No longer free |
| Cloudflare Worker in front of the api | Extra moving part; the Vercel rewrite is enough |
| Mantine, HeroUI, Flowbite | Clash with shadcn/Tailwind (see `docs/agents/ui.md`) |
| Formal brainstorm Q&A for Phase 5 | User busy; Claude made the design calls and wrote them in `.scratch/phase-5-ui/spec.md` and decisions.md for later review |
