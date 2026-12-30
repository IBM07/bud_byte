# Landing page (`/`): "The Day Alex Forgot"

Source of truth for how the landing page is built (rewritten 2026-12-10; live since 2026-12-12, PR #13, commit `bbc86b8`). Design intent: `design-system/budbyte/pages/landing.md`. Product facts: `PRODUCT.md`. Decision record: `docs/adr/0006-landing-3d-story-engine.md`. Spec, tickets, overnight log, perf log: `.scratch/landing-3d-story/`.

The whole page is ONE scroll journey: a fixed full-bleed 3D office behind everything (hero H1 to footer). Words are paper cards floating over it. Plain three.js, no React inside the engine, no new dependencies.

## Page structure
1. **Story** (`#story`, chapters 1-9, `chapters.ts` CHAPTERS): morning, slips, small misses, low point, say it once, recall (4 feature cards), nudge + away-from-desk approval, done, invitation. Driven by `p`.
2. **Epilogue** (stations, `chapters.ts` EPILOGUE): Trust, How it works (3 steps), FAQ, Closer. Driven by `q`. Same world, evening to next morning.
3. Footer.

Copy: BudByte is "an early version"; the main button says "Try BudByte" (owner, 2026-12-28).

Copy rules (unchanged): no testimonials, stats or logos; demos are labelled "Demo"; the story never shows a T3 action.

## Architecture
- **Fixed canvas.** `story/story-stage.tsx` renders a fixed full-viewport layer: flat mood colour, the SVG fallback, and the lazy `story/world-canvas.tsx` canvas. `world-canvas` mounts `createWorld` (`story/engine/create-world.ts`) and wires it to the store.
- **Free region.** `[data-picture]` is an invisible box: full width from below the nav down to the docked card (`100svh - --cap`). On short landscape screens (the `side:` variant: landscape and height <= 480 px) it sits right of the card column `--col` instead. `world-canvas` passes the box's content rect as `frame()`. Layout variables live in `story.tsx` (`--cap`, `--hold`, `--col`, `--edge`).
- **Docked caption (2026-12-11, owner: "move these below").** Cards are short wide paper strips at the bottom, like a subtitle, so the scenery stays in view. `--cap` is the band height: 30svh, 34svh on portrait phones. Each panel holds a sticky `dock` (exported from `story.tsx`, used by `Station` too) of height `--cap`; a taller card overflows upward. Ordinary cards fit `--cap`; chat, trust, FAQ and closer (`data-tall`) may reach 45%. The dock lets the pointer through; only the paper takes it. Wide cards are two columns from `md`. Phone portrait hides the hero's proof chips and the "Free. No card." line (still in the DOM).
- **Top nav** (`landing-nav.tsx`, owner 2026-12-11): three plain chips, no outer pill: logo chip and GitHub chip (`min-h-11 rounded-xl border bg-paper shadow-md`; GitHub hidden below `sm`) and a solid primary "Try BudByte" (the same words as the other buttons). Cards have no tape patch (removed with its CSS).
- **Chat card.** Once scripted by scroll, the thread has a fixed height and keeps the newest message in view (`FIXED_THREAD` in `story/story-chat.tsx`); `phone.tsx` is unchanged.
- **Lens shift.** `lensFor(shot, view, free)` (shots.ts) frames the shot for the free region's aspect, then widens the projection to a virtual frame covering the whole viewport; `create-world` applies it with `camera.setViewOffset(fullW, fullH, x, y, w, h)`. The subject sits in the free region while the scene continues behind the cards. `shot.fov` is the vertical fov across the FREE region. A degenerate free rect falls back to the whole view.
- **Rule:** cards never cover the held subject (`e2e/story-layout.spec.ts` checks the band; the shots decide what is in the open space). Check shot changes against the WHOLE viewport too: the scene bleeds past the picture box, so legs, hands or the void beyond the diorama's open side can show there. Framing is by shot design per aspect (`cameraFor` backs off for narrow boxes), not per-device tuning.
- **Pointer parallax:** damped yaw/pitch nudge; `pointer: fine` and not reduced motion only.
- **Data flow:** GSAP ScrollTrigger (`story/use-story-progress.ts`, dynamic import) writes `p` and `q` into `story/story-store.ts`; the engine eases them (critically damped) and renders `samplePage(p, q)` each frame; stage and cards read the store imperatively (no React renders per frame).

## Office props and layout
- The office is code-built geometry merged into one vertex-coloured mesh (`props/office.ts`); props come from Blender reference models rebuilt in code (no model files): `desk-props.ts` (lamp, mug, plant, notebook, sticky notes, phone, takeaway box), `room-props.ts` (wall calendar, bin, mail pile, sticky-note wall, blinds, shelf set, jacket, power strip, cables, socket), `furniture.ts` (shared task chair, laptop), `alex-accessories.ts` (glasses, neck headphones, lanyard, tote bag), `colored.ts` (bakes a flat colour and places a geometry). Never lime: lime is BudByte's. `detail` < 2 (lite) lowers segment counts. Tests: `desk-props.test.ts`, `room-props.test.ts`, `batch3-props.test.ts`.
- **`props/layout.ts`** holds the positions other code needs (pure data, re-exported by office.ts): `OFFICE` (incl. `clock`, inside the memory board's frame, and `lampAim`, the desk top in front of the monitor), `BOARD_SLOTS`, `BOARD_CARD_SCALE`. `layout.test.ts` keeps the clock inside the board and clear of the cards, and the lamp aim on the desk in front of the monitor.
- **Desk lamp:** the shade (`lampGeometry(..., target)`), the light pool (`bbLamp` in `uniforms.ts`, `uLampAim`: the pool leans from below the lamp toward the aim point with height) and the dust cone (`dust.ts`) all point at `OFFICE.lampAim`. Light below desk height is dimmed to 40% (the desk blocks it).
- **Monitor screen** (`props/clutter.ts`): redrawn only when `screenKey` (`props/screen-key.ts`) changes; the form's key uses `floor`, so the finished form (with its "waiting for OK" banner) gets its own redraw.
- After moving anything: update EPI_SHOTS (below) and re-render the stills.

## Two progress values
- **`p` (0..1):** one ScrollTrigger over `#story` (`top top` to `bottom bottom`). `STORY_LENGTH_SVH = 1250`.
- **`q` (0..1):** over `[data-station]` elements (`pageProgress` in chapters.ts). Station i of N owns `[i/N, (i+1)/N]`. q is measured from the **entry line** (`ENTRY_LINE = 0.85` of the viewport height: the station's top at 85% means its card has just arrived), so the shot is in place while its card is on screen, not one station late. A station ends where the next begins; the last ends at max scroll. `q = 0` until the first station enters. Re-measured on every ScrollTrigger refresh (resize, fonts).
- `samplePage(p, q)` (engine/sample-story.ts): `sampleStory(p)` while `q = 0`; otherwise `sampleStory(1)` with epilogue tracks (clock, warm, lamp, night, tiers, ticks, heroTick, plane2, buzz, away) keyed on q. Each track starts at the story's final value (seamless hand-over).
- Camera: `shotAt(p)`, and once q > 0 `epiShotAt(q)` (EPI_SHOTS; its first key is the last SHOTS key).
- `stageColor(state, dark)` gives the flat stage colour: mood colour sunk toward navy by `night`.

## Add a chapter (story)
1. Add the entry to `CHAPTERS` (start/end/rest on p, `when`, copy, `alt`, optional `panels`). Ranges must tile 0..1.
2. Add camera keys in `SHOTS`, pose keys (pose track, `engine/character/poses.ts`), and tracks in `sample-story.ts`. Add `LABELS` if tests or seeking need them.
3. Run `chapters.test.ts`, `shots.test.ts`, `sample-story.test.ts`.

## Add a station (epilogue)
1. Add `{ id, name, when, alt }` to `EPILOGUE` and the id to `StationId`. Order = page order. Slices are equal, so adding one shifts every station's q range: re-check all keys.
2. Wrap the section in `<Station id="...">` (`landing/station.tsx`; sets `data-station`, `data-qcard`, `data-q0/q1`, height in svh, sticky card). Content taller than the screen uses `stationScroll`.
3. Re-key `EPI_SHOTS` and the epilogue tracks in `samplePage`.
4. Run the shot tests; check the card is visible while its shot holds (about 30%-80% of the station).

## Shots
- A `Shot` is data: `target`, `yaw`, `pitch`, `radius` (a sphere that must stay in frame), `fov`. Keys interpolate with `easeInOut` (mean of smoothstep and smootherstep).
- `shots.test.ts` guards:
  - **never jumps:** camera step per 1/2000 of p (0.12 m; the ch9 reveal past p 0.915 gets 0.22) and per 1/4000 of q (44 m per screen of scroll, the opening dive in the first 10% of q gets 80; assumes about 7.2 screens of q);
  - keys sorted; the epilogue's first key equals the story's last shot; the subject sphere fits at every aspect; the camera stays inside the room and above the floor (and below the wall top after the dive);
  - **clearance:** the epilogue camera stays at least `ALEX_CLEARANCE` = 0.55 m from `ALEX_HEAD` and `ALEX_TORSO` at every aspect, and keeps 0.9 m in portrait (aspect 0.46), still under the jump cap. Fix by adding waypoints (as how-1 to how-2 do), not by loosening a test;
  - `lensFor` lands the subject at the free region's centre; skyline visibility fades smoothly.
- EPI_SHOTS positions are copied from `props/office.ts` (OFFICE, BOARD_SLOTS) because shots.ts must not import three. Update both if the office moves.
- `skylineVisibility(cameraPos)` fades the city so it shows only behind the window.

## Card fader (`story/story-runtime.tsx`, `useCardFader`)
- One card at a time. Story cards: `data-card` with `data-p0/p1`. Station cards: `data-qcard` with `data-q0/q1`.
- Fade in `smoothstep(0, 0.12)` (the first story card starts visible) or `smoothstep(0.12, 0.24)` (stations: after the previous card has gone). Fade out `smoothstep(0.76, 0.9)` (story) or `(0.66, 0.8)` (stations) of the card's local range. The last story card also leaves as q rises past 0..0.012; the last station never leaves.
- Cards rise 12 px into place; story cards also drift +-4 px with progress (kept inside the dock's 8 px bottom margin). Highlighter marks (`MarkOnView`) count as in view anywhere on screen, with no bottom margin, because docked cards sit at the foot of it; `[data-pending]` holds the swipe until the card is shown. A card whose top enters the nav band (`NAV_CLEAR` 76 px) fades out first.
- **Focus stays visible:** a card holding keyboard focus is forced to opacity 1 (focusin/focusout). Faded cards get `pointer-events: none` below 0.5 (never `visibility: hidden`, so screen readers and Tab still reach every card). Opacity under 0.02 snaps to 0.
- **Chapter control** (`story/chapter-rail.tsx`): one horizontal bar (previous, nine dots or "n / 9" on narrow screens, next, pause) sitting on the top edge of the visible story card. The fader publishes `--bar-top` from the most visible card; the bar hides in the epilogue. Reduced motion (and the no-timeline fallback): a solid strip on the bottom edge, as wide as the words, because the cards scroll by and a floating pill lay on their text.
- **Colours in the room** (`engine/palette.ts`): paper, ink, marker and screens use the LIGHT tokens in both themes; the world shader (`uDark`) darkens the room. With the dark tokens a note was darkened twice and came out black.
- Reduced motion: the fader is off; chapters stack. The active chapter (rail, Next/Previous) is the last chapter section whose top has passed the middle of the screen (`chapterInView`), not a share of scroll progress.

## Performance system
- **Tier** (`engine/perf/device-tier.ts`, `scoreTier`): 0 = stills only, 1 = lite, 2 = full, 3 = ultra. Tier 0 for reduced motion, Save-Data, no WebGL2 (three.js requires it), software renderers (SwiftShader), < 2 GB or < 2 cores, weak GPU with coarse pointer. Tier 1 for coarse pointer, weak GPU, < 4 GB or < 4 cores. Tier 3 for a strong GPU with >= 8 GB and >= 8 cores. Overrides: `?story=static` (0), `?tier=N`.
- **Poster** (story-stage): a real still of the scene (`public/story/*.webp`, made by `apps/web/scripts/render-stills.mjs` from the live scene in real Chrome; light + `-dark` variants, hero landscape + portrait; see `public/story/PROVENANCE.md`) is server-rendered in the fixed layer from first paint (`<picture>`, `fetchpriority=high`, `object-cover`; a data-URI `img` fallback so reduced-motion visitors fetch nothing). When the live canvas has its first frame it fades in over it (600 ms), then the poster drops. Tier 0 / `?story=static` / before the 3D loads: the same layer swaps in the still for the current chapter or station (`apply()` in story-stage). Reduced motion hides the stage; each chapter/station shows its own still instead (`story/rest-still.tsx`, below). Regenerate stills after any scene, shot or palette change.
- **Load gating** (story-stage): the three chunk loads after window `load` plus the first interaction, or a timer (desktop `DESKTOP_MS` 2.8 s, coarse pointer 2.5 s; 2.0 s measurably fails desktop Lighthouse TBT), then `requestIdleCallback` (timeout 1.2 s). The poster covers the wait. The world builds in slices and warms one material per task before the first frame; the stage then crossfades from the flat picture.
- **Governor levels** (`perf/governor.ts`, best first): `ultra` (dprCap 3, 9e6 px, shadow map 4096, atlas 4096), `full` (dprCap 2, 6e6 px, shadow 2048, outlines and edges), `no-shadows`, `no-outlines`, `lite` (2.5e6 px, dprCap 1.5, floor 0.85, no grain, outlines or shadows, fewer thoughts). Start: tier 3 ultra, 2 full, 1 lite. Settings: `settingsFor` in create-world.ts.
- **Down:** p75 of a 90-frame window above 24 ms for 3 s sustained, and only once resolution is at its floor. Into `lite` from a tier 2+ start needs p75 above 33 ms for 4 s. **Up:** p90 below 18.5 ms for 8 s at max resolution, at most 2 climbs, never above the start level.
- **Spike handling:** frames over 100 ms are outliers (ignored, plus 2 after); 60 frames ignored after a level change; initial build time ignored; a jump gate (`createJumpGate`: |dp|+|dq| > 0.02 in one frame, then 500 ms) keeps rail clicks and seeks from counting; shared median helper.
- **Dynamic resolution** (`perf/resolution.ts`): pixel ratio follows an EMA of frame time between floor and cap. Down 10% per 500 ms when above 19 ms for 400 ms; up 5% per 1.5 s when below 17.5 ms and not within 5 s of a drop; frames over 250 ms ignored. Full tiers floor at 1.0 (a soft picture is the worst failure). Cap = min(dpr, dprCap, sqrt(pixels / (w*h))).
- **Shadow schedule** (`perf/shadow-schedule.ts`): `shadowMap.autoUpdate = false`. While scrolling it redraws every 3rd frame; a fast scroll (|dp| > 0.004 per frame) skips with one catch-up redraw when settled; idle motion redraws every 6th frame unless paused.
- **Pause control:** idle motion (breathing, blinks, drifting thoughts) has its own clock and a pause button (WCAG 2.2.2).
- Also: rAF stops off screen or in a hidden tab; everything disposed and the context released on unmount; baked vertex-colour AO (`props/office.ts`); the city (`props/skyline.ts`) only retints per frame.

## Fallbacks (none of these request the three chunk)
- Tier 0 (incl. SwiftShader and no WebGL), `?story=static`: the per-chapter **stills** (see Poster); `prefers-reduced-motion`: stage hidden, cards stack, no fader, `data-tier=0`; each chapter/station shows its still (`RestStill`: native-lazy light/dark `<img>`, stacked above the card, beside it on `side:`; no three chunk, no crossfade).
- **Display font held back (mobile LCP):** Bricolage (131 KB) is `preload:false` and, on the landing only, swapped in right after `load` by a zero-delay timer (`.fonts-ready`, set in story-stage); until then `html:has([data-picture]):not(.fonts-ready)` in globals.css uses the metric-matched fallback. Next keeps a left route's DOM hidden, so story-stage adds `.landing-away` to `<html>` on unmount and both landing-only rules (this one and the large-screen root font size) check `:not(.landing-away)`. Lighthouse mobile LCP is simulated from every byte requested before the largest paint, so this took mobile from 89 to 94. Gating Atkinson too or swapping at 1 s raised TBT (relayout); do not. Layout e2e waits for `html.fonts-ready`.
- **WebGL context loss:** the canvas is removed and the stage falls back to the stills; page and text intact (three may log a benign `WEBGL_lose_context` warning).

## Debug hooks (`?debug`)
- `window.__story` (also with `NEXT_PUBLIC_STORY_DEBUG=1`): `seek(label | p)`, `seekChapter(n)`, `seekStation(id)` (scrolls to 55% of the station: shot arrived, card pinned), `sample(p, q)`, `q()`, `state()` (= `samplePage(p, q)`), `labels`.
- `window.__world.stats()`: level, fps, calls, triangles, dpr, size, shadows, res.
- A HUD with p, chapter, clock, clarity, fps and a scrubber.
- `seek` needs the ScrollTrigger bounds, which exist only after GSAP has loaded.

## Measured numbers
Latest (2026-12-11, caption-bar build, `npx -y lighthouse@13.6.0`, prod build on localhost): desktop Performance 99, a11y/BP/SEO 100, CLS 0.011; mobile median 92 over six runs (TBT 88 ms, LCP 3.25 s), same as the build before the caption bar. Readings of 57-69 on the same day were the PC being busy: compare builds side by side, several runs each. Not re-measured after the props, clock/lamp and review fixes (2026-12-12): re-run on the live site.

### History (2026-12-10, prod build on localhost:3200, Intel UHD, Lighthouse 12)
| | Perf | A11y/BP/SEO | LCP | TBT | CLS |
|---|---|---|---|---|---|
| desktop (2 runs) | 76, 77 | 100 | 0.9 s | 460 ms | 0 |
| mobile (run 2; run 1 was a noisy 46) | 74 | 100 | 4.1 s | 480 ms | 0.001 |
| baseline before this work (mobile / desktop) | 57 / 69 | 100 | 4.1 / 0.8 s | 2590 / 960 ms | ~0 |

- The three chunk is about 637 KB. LCP element: the hero card (`section#ch1 .paper`). Remaining diagnostics: bootup of the three chunk, about 75 KiB unused JS.
- Full-page scroll at 1440x900: 60 fps at most samples; desktop governor goes at most `full` to `no-shadows` at dpr 1.0. Phones sit at `lite`, about 28 fps (open).
- Full scroll console: 0 errors or warnings. All fallbacks pass.
- The ticket's Lighthouse >= 95 target is NOT met. Numbers come from one iGPU and are noisy.
- These were before the overnight TBT work; the morning of 2026-12-10 measured desktop 99 and mobile 92-93 (`.scratch/landing-3d-story/morning-report.md`).

## Tests
- Unit (`node --test`, 139 in the web app on 2026-12-12): chapters, shots, sample-story, governor, resolution, shadow-schedule, device-tier, props (desk, room, batch 3, layout), screen-key.
- e2e: `e2e/story.spec.ts`, `e2e/story-layout.spec.ts` (docked band, one card at a time, control covers no text, a real click on Approve; six screen shapes), `e2e/story-robustness.spec.ts` (renderer fails to start, wheel over a tall card, type size after leaving the page), `e2e/smoke.spec.ts`.
- Full local run: `CI=1 pnpm --filter @budbyte/web exec playwright test --workers=2` (4 workers make app tests fail under load). Delete `apps/web/playwright-report/` before `pnpm lint`: ESLint reads its bundled JS.
- Screenshots of the real 3D: Playwright with `channel: "chrome"` and `--enable-gpu --use-angle=d3d11 --ignore-gpu-blocklist`; plain headless Chromium is SwiftShader, which is tier 0 (stills).

## Gotchas
- Kill a stale preview on 3200 with PowerShell `Stop-Process` (Git Bash `taskkill` can miss it); a stale server on a new `.next` returns 500s.
- `ssr:false` must sit in a client component (Next 16): `story-stage.tsx` holds the `dynamic()` import.
- GSAP and Lenis are dynamic imports so they stay off the first-load path.
- `.highlight` lives in `@layer components` (unlayered, it once beat `text-fg`).
- Lucide v1 has no brand icons (the GitHub button uses `Star`).
- Git Bash rewrites args starting with `/` into Windows paths: pass route names without the slash to scripts.
- Re-render the stills after a scene, shot, palette or prop change: start a prod server on 3200, then `node scripts/render-stills.mjs` (real Chrome); commit the WebPs with `public/story/PROVENANCE.md`.
- Clicking Approve in e2e: `locator.click()` scrolls the sticky card away; use `dispatchEvent("click")` or a mouse click at the button's box. Seeking right after load can land short: `seekTo` polls.

## Robustness rules (from the 2026-12-12 review; e2e/story-robustness.spec.ts)

- A renderer that cannot start, or a 3D chunk that fails to load, leaves the flat picture up; it never replaces the page.
- Tall station cards take the mouse wheel first (Lenis `allowNestedScroll`).
- Reduced motion: the active chapter is the section in view, not a share of scroll progress.
- No scroll timeline: every story chat shows all its lines.
- Chapter 7 auto-approves mid-panel (`ch7.approve`), so the result is read before the card fades.
