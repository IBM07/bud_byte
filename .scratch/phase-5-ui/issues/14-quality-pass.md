Status: done; Lighthouse Performance 92 on /today accepted until Phase 2 (phase 2 ticket 03)
Type: chore
Blocked by: 05-13
Acceptance: axe clean, keyboard-only + reduced-motion walkthrough, Lighthouse >= 95, screenshots in docs/screenshots/phase-5/

# Quality pass

## Comments
- 2026-11-28 (from ticket 15): screenshots of every route at 360/1440 x light/dark plus the landing at 360/768/1024/1440 are in docs/screenshots/phase-5/impeccable/. Keyboard + reduced-motion walkthrough of the landing passed. Still open: axe, Lighthouse, Vitest, board edge auto-scroll, mobile 4x scroll tasks (see known-issues).
- 2026-11-29: done on `feat/ui-quality-pass`.
  - axe: `e2e/a11y.spec.ts` scans 11 pages x light/dark against WCAG 2.2 AA; all clean. Fixed: landing story's dimmed beats (40% opacity, 1.8:1) now muted ink; label-in-name on Settings "Add your key" and chat capture chips.
  - Keyboard + reduced motion: `e2e/keyboard.spec.ts` tabs through 11 pages in both motion modes; every stop on screen with a visible focus change. Fixed: chat composer ring, Memory tab panels (`outline-none` hid it).
  - Theme switch: roving tabindex (one tab stop, arrows/Home/End select).
  - Board: edge auto-scroll while dragging (`lib/edge-scroll.ts` + `use-edge-scroll.ts`).
  - Vitest: `src/lib/*.test.ts` (diff, todos, edge-scroll), in `just test` and CI.
  - Hydration: `e2e/fixtures.ts` makes `page.goto` wait until every control is hydrated and committed and no View Transition is running; ESLint forces specs to import it; retry loops removed. Root cause of the old flakes: the View Transition that plays when streamed content reveals swallows clicks for ~200 ms. Whole suite 178/178 over 2 repeats.
  - Code review fixes: edge scroll carries sub-pixel steps (it stopped on rounding), only arms once a drag leaves the zone it started in, and detects the page end from scrollHeight; Alt/Ctrl/Meta+arrow left to the browser in the theme switch and FilterPills.
  - Perf at 4x CPU (phone): TBT ~60-90 ms, LCP ~230 ms, CLS 0, no scroll long tasks.
  - Lighthouse (owner OK'd `npx lighthouse`): Lighthouse 13.6 (mobile) on 2026-11-29: Accessibility, Best Practices and SEO 100 on all 11 pages; Performance 96-100 on 9, but /today 92 and /settings 92 on production (88-89 on a local build). Root cause and options in known-issues.
  - Lighthouse found a bug axe missed: `aria-label` on plain elements (loading skeletons, typing dots, suggestion chips, pairing code, column counts). Fixed with roles or sr-only text; an ESLint `no-restricted-syntax` rule now blocks it.
  - Screenshots: docs/screenshots/phase-5/quality-pass/.
  - Owner's decision: /settings fixed now (static header description; Performance 92 -> 100), /today accepted at 92 and re-measured with real data in Phase 2 (`.scratch/phase-2-auth-gateway-chat/issues/03-lighthouse-today-real-data.md`). Screenshots: `settings-intro-mobile-{light,dark}.png`.
