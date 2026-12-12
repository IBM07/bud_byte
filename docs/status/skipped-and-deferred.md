# Skipped and deferred

Things left out on purpose. Each says why and when it comes back.

## Deferred
| Item | Why | Comes back |
|---|---|---|
| Phases 2 to 4 (auth, LLM gateway, chat, memory, nudges) | User busy, no API keys or accounts yet (2026-11-17) | After Phase 5, once keys are in `.env` |
| Live deploy (Render, Vercel) | Needs accounts (Neon done) | Any time the user creates them |
| Email magic-link login | Needs a sending domain (~1 week, 2026-11-15) | Phase 2, behind a feature flag |
| Real data in the UI | No backend features yet | Mocks swapped per screen as Phases 2 to 4 land |
| Linking a Telegram account from the web (spec: "settings (linked accounts)"). The api and bot support it; Settings only shows the linked account | Every account starts from Telegram today, so there is nothing to link to (2026-12-12) | With email login |
| At-least-once job queue (BLMOVE + reaper) | Phase 1 retro item, not needed for the skeleton | Phase 2 ticket 01 |
| In-process worker flag | Needed for Render (Northflank dropped) | Built 2026-11-29 (PR #7) |
| Teach-once skills | Scope control | v1.1 |
| `packages/ui` shared component package | Only one app uses the UI today | Phase 6 (desktop app) |
| Desktop tray mini-window UI | Needs the Tauri app (Phase 6) | Phase 6 |
| Landing: phone chat card UI fixes (`phone.tsx`) | Owner (2026-12-09): "we'll fix the phone UI later" | When the owner asks |
| Landing: sharper 3D on phones | Phones run the `lite` level to stay smooth; sharper means slower | When the owner asks |
| Landing: `story-budget.mjs` size check in CI | Not wired up during the build | Phase 5 ticket 14 or Phase 8 |
| Close the leftover Telegram tab after web sign-in ([ticket](../../.scratch/after-launch/issues/01-close-telegram-tab-after-sign-in.md)) | Owner decision (2026-12-05): polish waits for the full product | After the entire product is built; remind the owner |
| Remember "setup done" on the account, not per browser ([ticket](../../.scratch/after-launch/issues/02-remember-setup-on-the-account.md)) | Same decision; needs a database and API change | After the entire product is built; remind the owner |

## Skipped (not doing)
| Item | Why |
|---|---|
| Cerebras, GitHub Models as LLM providers | No longer free |
| Cloudflare Worker in front of the api | Extra moving part; the Vercel rewrite is enough |
| Mantine, HeroUI, Flowbite | Clash with shadcn/Tailwind (see `docs/agents/ui.md`) |
| Landing: the 3D logo morph at the end of chapter 9, and a split screen in chapter 7 | Cut in P4 (2026-12-09): cost and legibility; the pull-back and a single shot read better |
| Formal brainstorm Q&A for Phase 5 | User busy; Claude made the design calls and wrote them in `.scratch/phase-5-ui/spec.md` and decisions.md for later review |
