# Decisions log

Newest first. Architecture decisions with long-term weight also get an ADR in `docs/adr/`.

- **2026-11-17** Phase 5 (UI) is pulled ahead of Phases 2 to 4 because the user can't provide keys yet. Screens run on typed mock data behind `apps/web/src/lib/data/`.
- **2026-11-17** Claude makes the Phase 5 design calls without a brainstorm Q&A (user busy). They are recorded in `.scratch/phase-5-ui/spec.md`; the user can override any of them.
- **2026-11-17** Status docs live in `docs/status/`, one file per concern, updated after every increment.
- **2026-11-15** Repo name stays `IBM07/bud_byte` (underscore).
- **2026-11-15** Normal `git push` asks for approval through the hook; destructive git stays blocked.
- **2026-11-15** Blank `.env` values count as unset; tests never read the developer's `.env`.
- **2026-11-15** Hosting: Northflank + Neon + Vercel (ADR 0001). LLMs only through the gateway (ADR 0002). uv + pnpm + just monorepo (ADR 0003).
- **2026-11-14** UI stack: shadcn/Radix + Tailwind + Motion; GSAP and Lenis on the landing page only (`docs/agents/ui.md`).
