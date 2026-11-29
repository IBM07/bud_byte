Status: done except Lighthouse (needs the owner, see known-issues)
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
  - Lighthouse: not run (`npx lighthouse` blocked by the auto-mode check); owner to run it or OK it.
  - Screenshots: docs/screenshots/phase-5/quality-pass/.
