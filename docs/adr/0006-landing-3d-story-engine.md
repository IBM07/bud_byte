# 6. Landing page as a full-bleed 3D scroll story

Date: 2026-12-10 · Status: accepted (amended 2026-12-11 caption bar, 2026-12-12 fallbacks; live since PR #13)

## Context
- The landing page must show a forgetful person's day, and BudByte catching it. A pinned phone mock and a 3D scrap field told that in pieces; the owner wanted one continuous story across the whole page, with a "world-class, motion-first" feel (`docs/agents/ui.md`).
- Everything is free and must run on modest hardware (Intel iGPUs, phones). Lighthouse, accessibility and reduced motion still matter.
- Earlier attempts: React Three Fiber (905 KB raw, a 388 ms long task) and a feathered picture box beside the cards, with flat sections after the story.

## Decision
- **Plain three.js engine, no React inside.** `createWorld` renders `samplePage(p, q)` every frame. Pure data and tracks (chapters, shots, poses, sampling, governor, resolution, shadow schedule, device tier) are unit-tested with `node --test`. No new dependencies.
- **One fixed full-bleed canvas behind the page.** A lens shift (`camera.setViewOffset`) places the shot's subject in an invisible free region (`[data-picture]`), so cards sit over the continuing scene and never over the subject.
- **Cards are docked captions** (amended 2026-12-11). The first layout had a card column beside or below the subject; the owner found it sat in the middle of the picture. Cards are now short wide strips at the bottom (at most 30-34% of the height, 45% for chat and the long sections), with the scene framed in the open space above. Short landscape screens keep the side-by-side layout. Rejected: a slimmer side column (still covers the scenery) and hiding text while scrolling (the owner wants to read and look at once).
- **Two scroll values.** `p` runs over the story chapters; `q` runs over the post-story stations (Trust, How it works x3, FAQ, Closer), measured from an entry line at 85% of the viewport so shots arrive with their cards. GSAP ScrollTrigger writes both into a tiny external store.
- **Camera shots as data**, with tests: the camera never jumps, never passes through Alex's head, stays in the room.
- **One card at a time**, via a fader keyed to `data-p0/p1` and `data-q0/q1`; focus keeps a card visible.
- **Layered performance control:** device tier at load, continuous dynamic resolution (floor 1.0 on full tiers), a discrete governor for rebuild levels (ultra, full, no-shadows, no-outlines, lite) with spike tolerance, a shadow-map schedule, and load gating after `load` + idle.
- **Fallback is rendered stills plus stacked cards** (amended 2026-12-10: real WebP stills from `scripts/render-stills.mjs` replaced the inline SVG) for tier 0, reduced motion, `?story=static`, context loss, WebGL1-only devices (three.js needs WebGL2) and a renderer or chunk that fails to start (amended 2026-12-12). The three chunk is never requested at tier 0.

## Consequences
- The scene is one asset the whole page depends on: any new section needs a station, a shot, epilogue tracks and a card, and the shot tests must stay green.
- EPI_SHOTS duplicates office positions (shots.ts cannot import three); a move in `props/office.ts` needs a matching edit.
- The three chunk is about 637 KB; it loads only after `load` plus the first interaction or a short timer, behind a rendered poster still. Lighthouse Performance (2026-12-11): desktop 99, mobile median 92; a11y, best practices and SEO 100. The 95 mobile target is not met.
- Phones run at `lite` and about 28-30 fps, so edges look jagged there.
- Every scene, shot or palette change needs the stills re-rendered (`scripts/render-stills.mjs`).
- Office positions shared with other code (clock, lamp aim, board slots) live in `props/layout.ts`, pure data with tests.
- Accessibility cost: one extra pause control, and all cards stay in the DOM in reading order (opacity-only fade).

## Alternatives considered
- **React Three Fiber:** rejected, larger bundle, long task, and React Compiler lint rejects mutating hook-returned objects.
- **Picture box beside the cards (earlier design):** rejected, flat sections after the story broke the continuity and wasted the screen.
- **Pre-rendered video or Lottie:** rejected, large, not responsive to aspect, no live theme or clock.
- **Dropping to stills on any slow device:** rejected in favour of tiers plus a live governor, so mid-range devices keep a lower-quality 3D.
- **One scroll value for the whole page:** rejected, the story's tuned ranges would shift whenever section heights change; `q` keeps the two independent.
