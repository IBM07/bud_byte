Status: done
Type: feature
Blocked by: 06
Acceptance: the whole page (H1 to footer) is one journey over the fixed canvas; shots never jump and clear Alex's head; one card at a time; fallbacks load no three chunk; gates green; Lighthouse Perf target decided (95 or a documented lower budget)

# P6: the whole page as one journey (overnight 2026-12-10)

Plan: `<plan file>`. Log: `overnight-log.md`, `perf-log.md`. Docs: `docs/frontend/landing.md`, ADR 0006.

## Built
- S1 full-bleed fixed canvas; invisible free region `[data-picture]`; `lensFor` + `setViewOffset`; pointer parallax.
- S2 set extension: window wall + layered skyline (`props/skyline.ts`), background desks, shelf, partition, pendants, baked AO.
- S3 fidelity and perf: load-gated init, sliced build, dynamic resolution, real sun shadows with a redraw schedule, crisp 2x text textures, governor levels ultra/full/no-shadows/no-outlines/lite with spike tolerance and jump gate.
- S4 whole-page journey: second progress value `q` over `[data-station]` (entry line 85%), `EPILOGUE`, `samplePage`, `EPI_SHOTS` (monitor tier ladder, phone, ticking board, approve + paper plane, night orbit, sunrise), `skylineVisibility`, night uniform, `Station` cards, card fader for p and q (focus stays visible).
- R1-R5 critique rounds: station timing, one card at a time, how-1 framing, head clearance (`ALEX_CLEARANCE` 0.55 m; portrait 0.9 m), a relaxed epilogue pose, portrait-aware paths, mobile trust card, slimmer rail, softer shadows.
- S6 verification: fallbacks pass; Lighthouse desktop 76/77, mobile 74 (46 outlier); a11y/BP/SEO 100; 111 unit tests at last count.

## What's left
- Lighthouse Perf >= 95 not reached (three chunk bootup, TBT ~460 ms; R6 TBT work was in progress). Decide: more splitting/deferral, or accept a documented budget.
- Phones sit at `lite` at about 28 fps.
- Desktop how-1: Alex's legs show at the left edge (minor). desk-06 fade frame was dark/muddy at R3 (re-check).
- Stills for the fallback (`render-stills.mjs`, PROVENANCE) replace the SVG at tier 0 / reduced motion.
- Re-verify on a real discrete GPU and a real phone; Intel UHD numbers are noisy.
- Update `DESIGN.md` mirror; impeccable finish review; retro; `just check` + `just e2e`; owner commits (nothing was committed overnight).
- Phone-chat UI fixes remain deferred.

## Comments
- 2026-12-10 morning: Lighthouse after the TBT work: desktop 99, mobile 92-93 (`morning-report.md`). Stills built. 117 unit, 71 e2e.
- 2026-12-12 closed: shipped in PR #13 with ticket 08 on top. Remaining items moved to `docs/status/known-issues.md` (phone `lite` level, desktop how-1 legs fixed by a tighter lens). Real discrete GPU and real-phone checks are still open: listed in `docs/status/known-issues.md`.
