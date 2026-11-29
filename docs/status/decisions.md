# Decisions log

Newest first. Architecture decisions with long-term weight also get an ADR in `docs/adr/`.

- **2026-11-29** Phase 2: **thin in-house LLM gateway** over OpenAI-compatible HTTP (httpx), not LiteLLM Router: small footprint on Render free, a reported 2026 LiteLLM supply-chain compromise, and all six providers speak the OpenAI format. Owner-approved. [ADR 0004](../adr/0004-thin-llm-gateway.md).
- **2026-11-29** Phase 2: **web sign-in by Telegram bot deep link + polling**; the Login Widget may be added later on the production domain as a desktop convenience. [ADR 0005](../adr/0005-telegram-web-login.md), [flow](../auth/telegram-login.md).
- **2026-11-29** Phase 2: **one conversation thread per user across channels** (`user:{user_id}`); each message records its channel. Replaces per-channel threads in the plan (spec D4).
- **2026-11-29** Phase 2: **shared Upstash stays, with a Redis key prefix** (`prod:` / `dev:`) on every key. A local worker only with a non-prod prefix; local Telegram testing uses the dev bot via `budbyte-dev-poll` (long polling), never a dev webhook on a local api. Details: [../services/upstash.md](../services/upstash.md).
- **2026-11-29** Phase 2: **email magic-link login deferred** (table and `email_login_enabled=false` flag only) until a sending domain exists.
- **2026-11-29** Provider facts changed (verified live): Groq's Llama chat models are gone (use `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`); Gemini `2.5-*` is closed to new users (use `gemini-flash-latest`, `gemini-flash-lite-latest`) and its OpenAI-compatible endpoint needs a Bearer header.

- **2026-11-29** Vercel: project `budbyte` in the owner's existing Hobby team, created by Claude with the Vercel CLI at the owner's request; Node pinned to 22.x to match CI.
- **2026-11-29** Render setup: service in the **IBM_Space** workspace; `BUDBYTE_WEB_ORIGIN` starts as a localhost placeholder and `BUDBYTE_SENTRY_DSN` stays unset until Vercel and Sentry exist (owner-approved). Production uses the same Neon database as dev for now.
- **2026-11-29** Claude says so before running anything against the owner's real Upstash, Neon or Telegram (the owner was surprised by dev Redis usage from verification runs).
- **2026-11-29** Production Redis **shares the dev Upstash database (`budbyte-dev`) for now**; no separate `budbyte-prod`. Before real users, create a new Upstash account with its own database and switch Render to it. Cost meanwhile: no local worker while production is live (it would take real jobs), and dev and production share the 500k commands/month. User-chosen.
- **2026-11-29** Backend host: **Render free instead of Northflank.** Northflank's create-service form required a payment method, which breaks the no-card rule. Render (ADR 0001's fallback, `infra/render.yaml`) runs one web service: the worker runs in-process behind `BUDBYTE_INPROCESS_WORKER` (Phase 2 ticket 02, pulled forward), crons become scheduled GitHub Actions. Costs: the service sleeps after 15 min idle, so the first Telegram message after a quiet spell takes ~30-60 s. Redis stays on Upstash. User-chosen.
- **2026-11-28** Dev Redis = Upstash free (us-east-1). The worker waits up to 25 s per idle BLPOP (configurable, max 25 to fit a ~30 s shutdown grace period), which keeps a 24/7 worker under the 500k commands/month free limit; so Upstash may also replace Northflank Redis in production (decide at deploy). Cost: a stop/redeploy can take up to 25 s.
- **2026-11-28** Landing page = impeccable "Persuade" mode (spectacle allowed); app screens = "Operate" mode (precision polish only, no 3D or decorative motion). User-approved.
- **2026-11-28** Landing structure "A: One forgetful day"; primary action "Try the preview" (`/sign-in`); proof = labelled scripted demos only (no testimonials or stats). User-chosen.
- **2026-11-28** Added `gsap`, `lenis`, `three` (+ `@types/three`), landing only and lazy-loaded (user delegated the choice). Tried `@react-three/fiber` + `drei` and `@gsap/react` (unused), removed: R3F pulled all of three plus a reconciler (905 KB raw, 388 ms long task); plain three.js with named imports is 526 KB and no long tasks on a real GPU.
- **2026-11-28** The 3D hero runs only at >= 1024px with motion allowed; phones/tablets show HTML scraps in a band above the headline (the 3D field collided with copy and nav at 768).
- **2026-11-28** Landing story never shows a T3 action (sending, deleting, paying are blocked in v1); its PC action is a T2 "Review carefully" form fill.
- **2026-11-28** One lime highlighter mark per viewport, also on the landing (finish review moved the trust mark from "asks" to the "Review carefully" tier).
- **2026-11-28** Surface briefs + direction contracts live in `design-system/budbyte/pages/<page>.md` (not `.impeccable/surfaces/`); MASTER.md stays the source of truth and DESIGN.md mirrors it.

- **2026-11-18** Destructive settings (remove device, delete account) use an alert dialog with Cancel focused; account deletion also needs the typed phrase "delete my account". BYOK keys go in a password field and are never shown again after saving.
- **2026-11-18** Approving a desktop action has no Undo (it may already be running); denying does. Low-risk (T1) requests offer "Always allow"; T2 never does, matching plan §6.
- **2026-11-18** To-dos board drag uses a grip handle (not the whole card) so the page still scrolls on touch and the checkbox stays easy to hit. The Move menu is the keyboard alternative and offers the same moves. Drop targets: Today = today (keep the time), Upcoming = tomorrow, Done = complete.
- **2026-11-18** Pages can opt into a wider content column with a `data-wide` attribute (used by the board); everything else keeps the 3xl reading width.
- **2026-11-18** Memory strength is shown as text opacity floored at 0.6 (keeps 4.5:1 contrast) plus a bar meter and a word (Strong / Steady / Fading), so it never relies on opacity alone.
- **2026-11-18** BudByte can only *suggest* profile edits; the user accepts or rejects them from a diff. The user's own edits also pass through a diff before saving, so nothing in the profile changes by surprise.
- **2026-11-18** Local Playwright runs use 4 workers (CI keeps its default) to avoid starving the single Next server.
- **2026-11-17** The highlighter animates `background-size` (paint-only) instead of a transform, because only a background can follow wrapped lines. This is the single documented exception to the transform/opacity motion rule.
- **2026-11-17** Data responses carry the server's `now`; screens compute relative times from it, never `Date.now()` during render (React purity rule, no hydration drift).
- **2026-11-17** Visual direction "the highlighter": sage paper, pine action colour, lime highlighter mark as the single signature element. Fonts: Bricolage Grotesque (display) + Atkinson Hyperlegible Next (body). The first draft (cream + serif + terracotta) was dropped because it is the most common generic AI look. Details: `design-system/budbyte/MASTER.md`.
- **2026-11-17** Plain-language nav labels: "Today" (home), "To-dos" (commitments). Routes `/today`, `/chat`, `/todos`, `/memory`, `/approvals`, `/activity`, `/settings`. `/` stays the public page (landing later).
- **2026-11-17** Mobile nav: 4 tabs + "More" sheet (Approvals, Activity, Settings, theme), keeping to the 5-tab limit.
- **2026-11-17** Design tokens live in `apps/web` for now; they move to `packages/ui` when the desktop app (Phase 6) needs them.
- **2026-11-17** Phase 5 (UI) is pulled ahead of Phases 2 to 4 because the user can't provide keys yet. Screens run on typed mock data behind `apps/web/src/lib/data/`.
- **2026-11-17** Claude makes the Phase 5 design calls without a brainstorm Q&A (user busy). They are recorded in `.scratch/phase-5-ui/spec.md`; the user can override any of them.
- **2026-11-17** Status docs live in `docs/status/`, one file per concern, updated after every increment.
- **2026-11-15** Repo name stays `IBM07/bud_byte` (underscore).
- **2026-11-15** Normal `git push` asks for approval through the hook; destructive git stays blocked.
- **2026-11-15** Blank `.env` values count as unset; tests never read the developer's `.env`.
- **2026-11-15** Hosting: Northflank + Neon + Vercel (ADR 0001). LLMs only through the gateway (ADR 0002). uv + pnpm + just monorepo (ADR 0003).
- **2026-11-14** UI stack: shadcn/Radix + Tailwind + Motion; GSAP and Lenis on the landing page only (`docs/agents/ui.md`).
- **2026-11-19** Onboarding makes the data disclosure a required checkbox (data is stored; free providers may train on messages), matching the plan's privacy stance.
