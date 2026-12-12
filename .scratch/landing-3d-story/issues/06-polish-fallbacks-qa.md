Status: done
Type: feature
Blocked by: 05
Acceptance: stills generated with PROVENANCE; reduced motion loads no three; story:budget passes; axe clean; Lighthouse Perf >= 95; just check + just e2e green; impeccable finish review; docs + ADR 0006; retro

# P5: polish, fallbacks, performance, QA

render-stills.mjs, reduced-motion stills, mobile tuning, budgets enforced in CI, a11y passes, docs, retro.

## Comments
- 2026-12-10 progress (overnight run; see 07-full-page.md and perf-log.md):
  - Done: SVG fallback verified for reduced motion, `?story=static`, SwiftShader, no GPU and context loss (no three chunk, 0 console errors over a full scroll); a11y, best-practices and SEO all 100; docs and ADR 0006 written (`docs/frontend/landing.md`).
  - Lighthouse Perf: desktop 76/77, mobile 74 (baseline 69/57). The >= 95 target is NOT met; remaining cost is the three chunk's bootup (TBT about 460 ms).
  - Still open: `render-stills.mjs` and stills with PROVENANCE (the fallback is the inline SVG for now); `story:budget` in CI; impeccable finish review; DESIGN.md sync; retro; `just check` and `just e2e` on the final tree.
- 2026-12-12 closed: stills with PROVENANCE built (`render-stills.mjs`), DESIGN.md synced, code review done and fixed, `just check`-level gates and the full e2e suite green, retro `docs/retros/03-landing-3d-story.md`, live in PR #13. Not met, accepted: Lighthouse mobile >= 95 (median 92); `story:budget` not in CI (deferred, `docs/status/skipped-and-deferred.md`); impeccable finish review replaced by the owner's own reviews; **axe waived** for this ticket: no standalone axe run, only Lighthouse accessibility 100 (a subset of axe rules). A full axe pass stays with Phase 5 ticket 14 (`docs/status/known-issues.md`).
