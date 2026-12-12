# Morning report: the landing page as one full-bleed 3D story (2026-12-10)

Everything is in the worktree `C:/cabal-wt/landing-3d`, branch `feat/landing-3d-story`.
*(Status 2026-12-12: merged and live in PR #13, see the last section.)* At the time: **nothing is committed or pushed**, as you asked.
- Checkpoints are file snapshots in `C:/cabal-wt/snapshots/00`–`12`.
- Each snapshot holds a `changes.patch` plus copies of the untracked files.

**Live preview:** http://localhost:3200/ ( add `?debug` for the scrub panel).

## What you'll see
- **One continuous scene.** It runs full-bleed behind the whole page, from the H1 to the footer.
  - The 9 story chapters carry straight on into six "stations": Trust, the three How-it-works steps, FAQ and Closer.
  - The light runs from Tuesday evening → dusk → night (FAQ under the desk lamp) → the next sunrise, when Alex walks in and waves above the footer wordmark.
- **The camera frames each shot around the cards.** Cards never cover the subject, at any size from 360 px phones to 2560 px screens.
  - This is enforced by tests: the camera never jumps, never clips Alex, his head is never a giant crop, and each station frames its subject.
- **Set and look:**
  - A full office: background desks, bookshelf, glass partition, plants, posters, pendants, a skyline through the window that changes with the time of day, and baked AO.
  - Real soft shadows and a 3-band toon ramp.
  - A deliberate "moonlit" grade for dark mode, and an ink-navy night.
- **Paper cards.** They have tape, grain and a slight tilt, a hand-drawn highlighter stroke, and a slimmer chapter rail with hover labels and a clock.
- **Large screens.** At 1920 and 2560 the whole composition scales up instead of floating small.
- **First paint is a rendered still of the 3D hero, not a placeholder.** The live scene fades in over it.
  - 34 WebP stills are made by `apps/web/scripts/render-stills.mjs`; their provenance is in `public/story/PROVENANCE.md`.
  - Tier 0, `?story=static` and the pre-3D moment use per-chapter stills.

## Numbers (before → after)
| | Before (P4) | Now |
|---|---|---|
| Lighthouse Performance, desktop | 69 | **99** (TBT 0 ms, LCP 0.9 s) |
| Lighthouse Performance, mobile | 57 | **92–93** (TBT 40–80 ms, LCP 3.2–3.3 s) |
| Accessibility / Best Practices / SEO | — | **100 / 100 / 100** |
| CLS | — | 0.006 desktop, 0.018 mobile (display-font swap at load) |
| Desktop fps (Intel UHD, 1440×900) | — | 60 at almost every sample; the governor now steps only `full`→`no-shadows` (it used to collapse to `lite`) |
| Unit tests | 52 | **117 pass** |
| e2e (Playwright) | 61 | **71 / 71 pass** (the layout spec passes 3 runs in a row) |
| Console errors over a full scroll | — | 0 |

**Fallbacks.** These were verified, and none of them loads the three.js chunk:
- reduced motion;
- `?story=static`;
- SwiftShader / no GPU;
- WebGL context loss.

## Bugs found and fixed along the way (real ones)
- **Hidden cards broke navigation.** Faded cards used `visibility:hidden`, which removed them from the accessibility tree. That broke the skip link and the rail's Enter key. They now use opacity and pointer-events.
- **Rail buttons couldn't be clicked.** The chapter rail sat *under* the story sections.
- **Closer card overflowed** on landscape phones.
- **Hydration was slow.** A 1.3 s main-thread block came from the WebGL probe at hydration. It now waits for load plus interaction or 2.8 s.

## Still open
1. **Mobile CLS is 0.018** (desktop 0.006). It comes from the display font (Bricolage, 131 KB) swapping in at page load; not preloading it keeps mobile Lighthouse at 92–93. A self-hosted subset would remove the swap.
2. **Phone uses the `lite` level.** It renders at about 28–30 fps at DPR 1.5 in headless tests. A real phone needs a check.
3. **how-1 ("Tell it once"):** fixed with a tighter lens. Only a faint corner of the chair shows.
4. **Reduced motion:** now shows the rendered still for each chapter and station, still with no 3D.
5. **Phone chat UI fixes are still deferred,** as you asked. `phone.tsx` was not touched.
6. **App screens.** The `.highlight` marker is now an SVG stroke used in chat/today/memory. It was checked for layout shift, but take a look.
7. **Code review.** `/code-review` (medium) ran on the whole worktree and found 10 issues. All 10 are fixed, with tests: an accessible root font size, a rail-focus card that stuck on screen, the theme toggle on stills, wasted still downloads, the station highlighter timing, the fallback when the animation library (GSAP) fails to load, fader layout thrash, font preload on app screens, highlighter tokens, and the smoke-test visibility check. Not yet done:
   - Security review (read-only): no high or medium findings. Two low ones, both fixed: local paths with your username were scrubbed from the `.scratch` notes, and stray server log files were removed.
   - `e2e/shell.spec.ts` still waits for `networkidle` before pressing Tab (a known nit);
   - `story-budget.mjs` is not wired into CI.

## Docs written
- `docs/frontend/landing.md` (rewritten)
- `docs/adr/0006-landing-3d-story-engine.md` (new)
- `design-system/budbyte/pages/landing.md` (synced)
- issues 05, 06 and a new `07-full-page.md`
- the night's round-by-round log, `.scratch/landing-3d-story/overnight-log.md`

## Suggested commit message
```
feat(web): landing page is one full-bleed 3D story, hero to footer

- Fixed full-bleed canvas with lens-shift framing (cards never cover the subject)
- Epilogue stations (trust, how it works x3, FAQ, closer) on a second scroll value
- Office set extension, skyline, soft shadows, toon grade, moonlit dark theme
- Perf: spike-tolerant governor, dynamic resolution, deferred 3D init;
  rendered WebP poster + stills (scripts/render-stills.mjs)
- Paper cards, slimmer rail, fluid scaling to 2560 px
- Fix: faded cards stay in the a11y tree; rail above sections
- Lighthouse desktop 99 / mobile 92-93, a11y/BP/SEO 100, CLS 0 to 0.017
- 117 unit + 71 e2e tests; docs + ADR 0006

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
```

## 2026-12-11: cards moved to the bottom
You said the cards and pager sat in the middle of the picture. They are now a short wide caption strip at the bottom, with the chapter control on its top edge and the scene framed above. Several camera shots were retuned for the new space, and the stills re-rendered. How it works: `docs/frontend/landing.md`. The Lighthouse numbers above were measured before this change.

## Caption-bar round: Lighthouse (2026-12-11)
Same build, `next start` on a busy machine, headless Chrome.
- Desktop: performance 99; a11y, best practices, SEO 100; CLS 0.011.
- Mobile with 3D: performance 57-69 in most runs (one run 93); TBT 1.1-6.2 s. Below the earlier 92.
- Mobile `?story=static` (no three.js): performance 88-93, TBT 60-100 ms.
- Not yet known whether the caption-bar change caused the drop: the previous build was not re-measured today.
- Open framing faults at 390x844: one chapter 3 frame has Alex mostly off screen; one chapter 5 frame cuts the head at the top.

## Follow-up (2026-12-11, owner review)
- Tape strips removed from all cards. Top nav restyled: solid logo chip, solid "Try it" button, no pill inside a pill.
- Chapter 3 rest point moved 0.27 -> 0.25 (was mid-pan with Alex cut off); stills re-rendered. Chapter 5 entrance unchanged: finishing it sooner breaks the camera speed limit.
- Mobile Lighthouse, six runs each, old build vs new, same machine: median score 92 vs 92, TBT 76 vs 88 ms, LCP 3.2 s both. The earlier 57-69 was machine load, not the caption bar.
- Tests: 118 unit pass; e2e 71/72 in the full run, the failed one (timeline chunk fails to load) passed 6/6 alone.

## Clock and lamp (2026-12-12, owner review)
- Wall clock moved inside the memory board (it overlapped the top rail).
- Desk lamp aims at OFFICE.lampAim (desk top in front of the monitor): shade, light pool and dust; floor spill dimmed. Layout data is now in engine/props/layout.ts with tests.
- 135 unit, 72 e2e pass. Stills re-rendered. Snapshot 20.

## Merged and live (2026-12-12)
- On the owner's go-ahead: the work was committed, `main` merged in, the code review's 10 findings fixed with tests, then PR #13 opened and squash-merged (`bbc86b8`).
- CI green, Vercel deployed, live page checked on desktop and phone. 139 unit, 116 e2e.
- Leftovers: `docs/status/known-issues.md`. Record of this round: `issues/08-caption-bar-and-review.md`. Retro: `docs/retros/03-landing-3d-story.md`.
