# Phase 5: Design system and app UI (pulled forward)

Status: in progress (started 2026-11-17)
Plan: approved plan §9; rules in `docs/agents/ui.md`.

## Goal
Build the full BudByte web UI, world-class and motion-first, on typed mock data. When Phases 2 to 4 land, swap the mocks for API calls without redesigning anything.

## Design calls made by Claude (user busy, no brainstorm Q&A; override any of these)
1. **Feel: "calm companion".** Warm, quiet, low cognitive load for ADHD-leaning users. One primary action per screen. No dashboards full of numbers. Text is short and kind.
2. **Palette:** warm neutral surfaces (paper-like in light mode, deep warm charcoal in dark), with one confident accent used only for the primary action and focus. Semantic colours for risk tiers (T0 to T3) and nudge states. Final values come from `ui-ux-pro-max` into `design-system/`.
3. **Type:** one expressive display face for headings, plus a highly readable sans for body text, both variable fonts through `next/font`. Large base size (17px) for readability.
4. **Motion:** springs from shared tokens (snappy, gentle, bouncy; 120/200/320 ms). Layout animations for lists that change (commitments, approvals). Reduced motion swaps movement for fades.
5. **Navigation:** left rail on desktop, bottom tab bar on mobile (360px and up). Sections: Home, Chat, Memory, Commitments, Approvals, Activity, Settings.
6. **Data layer:** `apps/web/src/lib/data/` exposes typed async functions (`getHome()`, `listMemories()`…) backed by in-memory mocks with fake latency, so loading skeletons are exercised. Mutations are optimistic. Types mirror the planned data model (plan §3).
7. **Mock mode is visible:** a small "Preview data" badge in the shell so nobody mistakes mocks for real data.
8. **Auth screens** are built but not wired. Telegram Login and the magic link come in Phase 2.

## Out of scope
- Real API calls (Phases 2 to 4), the desktop tray window (Phase 6), Tauri packaging (Phase 6).

## Exit criteria
- Every screen has empty, loading, error and success states, in light and dark, from 360px to wide.
- Keyboard-only and reduced-motion paths work; no console errors.
- Lighthouse ≥ 95 on the landing and home pages.
- Playwright smoke covers each route; screenshots of every state saved under `docs/screenshots/phase-5/`.
- `pnpm lint`, `typecheck` and `build` stay green in CI.
