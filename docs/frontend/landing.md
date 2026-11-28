# Landing page (`/`): how it is built

Source of truth for the landing page's implementation. Design intent (mode, audience, direction contract) lives in `design-system/budbyte/pages/landing.md`; product facts in `PRODUCT.md`. Built 2026-11-28 with the impeccable skill (ticket `.scratch/phase-5-ui/issues/15-impeccable-refine.md`, absorbs ticket 13).

## Story on the page
1. **Hero:** "You said you'd *call Sam*." over a field of paper scraps (an ordinary day's half-promises). Primary action: **Try the preview** → `/sign-in`. Secondary: Star on GitHub.
2. **One forgetful day:** five beats (08:12 mention → 11:40 forget → 14:05 nudge → 14:21 approve from the phone → 16:30 done) on a phone showing BudByte in Telegram.
3. **It asks before it acts:** the one pine colour field; the four risk tiers, worded exactly as `src/lib/tiers.ts`.
4. **Close:** "Put it down. BudByte's got it." + CTA + facts (free, MIT, data stored / export / delete).
5. **Footer:** GitHub, `/status`, theme toggle.

Copy rules: no testimonials, stats or logos (none exist; see PRODUCT.md "Evidence on Hand"). Demos are labelled "Demo. Scripted conversation." The story never shows a T3 action (sending, deleting, paying are blocked in v1); the PC action is a T2 "Review carefully" form fill.

## Files (`apps/web/src/`)
| File | Role |
|---|---|
| `app/page.tsx` | Server page: metadata, composition, `<SmoothScroll/>` |
| `components/landing/hero.tsx` | Server. Headline (LCP), subcopy, CTAs; places nav + field |
| `components/landing/hero-field.tsx` | Client. HTML poster scraps (SSR) + lazy 3D upgrade + crossfade |
| `components/landing/hero-scene.tsx` | Client, lazy. Plain three.js scene (`createField`), default-export React wrapper |
| `components/landing/scraps.ts` | Scrap texts and positions (3D, desktop poster `left/top`, phone/tablet band `m`) |
| `components/landing/day-story.tsx` | Client. Pinned (GSAP) vs stacked layout of the five beats |
| `components/landing/story-data.ts` | The beats and chat lines (shared constants keep the thread continuous) |
| `components/landing/phone.tsx` | Client. Phone mock; chat lines keyed by content so shared lines stay put |
| `components/landing/mark-on-view.tsx` | Client. Highlighter swipe triggered on scroll-in (`MarkOnView`, `MarkedText`) |
| `components/landing/trust.tsx` | Server. Pine drench + tier ladder |
| `components/landing/closer.tsx` | Server. Close + `Footer` |
| `components/landing/landing-nav.tsx`, `links.ts` | Top bar; `GITHUB_URL` |
| `components/landing/smooth-scroll.tsx` | Client. Lenis, lazy |
| `components/landing/use-media.ts` | `useMedia` (hydration-safe matchMedia) + `SET_PIECE_QUERY` |
| `app/status/page.tsx`, `app/status/api-status.tsx` | API health card, moved from the old placeholder home |

## Responsive behaviour
| Width | Hero | Day story |
|---|---|---|
| < 1024 (phones, tablets) | Scraps in a band above the headline (`h-[38svh]`, `md:h-[42svh]`); only scraps with `m` show; nav overlays the band | Stacked: each beat = time, title, body, its own compact phone; phones alternate sides from `md` |
| ≥ 1024 with motion | Full-bleed overlay; HTML poster first, then the 3D field crossfades in | Pinned: `h-dvh`, scroll scrubs through beats; big rolling clock, day rail, body crossfade, phone sized by viewport height |
| ≥ 1024, reduced motion | HTML poster only | Stacked |

`SET_PIECE_QUERY = (min-width: 1024px) and (prefers-reduced-motion: no-preference)` gates both set pieces. Tier ladder goes side-by-side with its heading only from `xl` (at 1024 the meaning column was crushed).

## Loading and performance
- Headline, copy and CTAs are server HTML; `/` prerenders as fully static (`○`).
- `three` (named imports, 526 KB raw) loads only on desktop with motion, WebGL available and Save-Data off, after `requestIdleCallback` (timeout 1.8 s), via `next/dynamic(..., { ssr: false })` inside a client component (Next 16 rule: `ssr:false` is not allowed in Server Components). The first version used React Three Fiber (905 KB raw, a 388 ms long task); it was replaced. The WebGL probe runs once per page and releases its context.
- GSAP + ScrollTrigger: dynamic `import()` inside `PinnedStory`'s effect, so only desktop downloads it. Lenis: dynamic import, skipped under reduced motion or `pointer: coarse`.
- Measured 2026-11-28 (prod build, `scratchpad/bundles.cjs`): `/` desktop JS 1387 KB raw incl. three (was 1765 KB with R3F); real-GPU probe: 0 load long tasks, CLS 0; `/` at 390 px 748 KB, no three. `/today` 756 KB, **no** three/gsap/lenis. `/sign-in` prefetches the landing's own 38 KB client chunk (it links to `/`), not GSAP.
- 3D scene budget: unlit `MeshBasicMaterial` planes sharing one geometry, canvas textures built one per frame, no post-processing, DPR <= 1.75, the rAF loop stops while the hero is off screen (IntersectionObserver) or the tab is hidden, everything disposed on unmount (incl. `forceContextLoss`), textures redrawn on theme change.

## Motion inventory (landing)
| Moment | Tech | Reduced motion |
|---|---|---|
| Headline swipe on "call Sam" | CSS `highlight-swipe` (`ui/highlight.tsx`) | 120 ms fade |
| Poster scraps settle in, 70 ms stagger | CSS `scrap-in` (`globals.css`) | fade |
| 3D scraps fly in from depth, bob, pointer parallax, scroll handoff (Sam's scrap comes forward, the rest recede) | three.js rAF loop | not loaded |
| Sam scrap's highlighter swipe (texture redraw, 420 ms) | canvas 2D | not loaded |
| Pinned story: scrub + snap to beat centres (ends left unsnapped so entering/leaving is never pulled back) | GSAP ScrollTrigger (`snap.snapTo`) | stacked layout |
| Rolling clock digits | Motion `AnimatePresence popLayout`, snappy spring | (desktop only) |
| Chat lines enter/leave, shared lines glide | Motion `layout` + gentle spring | fades |
| Done tick | Motion bouncy spring | fade |
| Marks swipe when scrolled into view | `MarkOnView` + `.highlight-off` | mark shown |
| Smooth scroll | Lenis (`lerp 0.11`, `anchors`) | off |

## Tokens added (landing only)
`--drench`, `--on-drench`, `--on-drench-muted`, `--drench-line`, `--paper`, `--paper-ink` in `styles/tokens.css` (light + dark), mapped in `globals.css` (`bg-drench`, `text-paper-ink`, ...). Contrast: drench-muted text 5.6:1 (light) / 6.7:1 (dark).

## Gotchas found while building
- `.highlight` was unlayered CSS, so `text-fg` on a mark lost to `color: inherit` (white text on lime in the pine section). It now lives in `@layer components`.
- React Compiler lint (`react-hooks/immutability`) rejects mutating values returned by hooks (R3F's `useThree().camera`, a `useMemo` texture). One reason the scene became an imperative `createField()` outside React.
- Code review 2026-11-28 fixes: poster hid early after a breakpoint round-trip (`ready` now resets when the scene unmounts); snap pulled visitors back at the story's ends; stacked story flashed on desktop before hydration (now `lg:motion-safe:invisible` until hydrated); rapid double theme clicks lost the reveal (token guard); `aria-live` sat on a remounting node (moved to the stable wrapper); WebGL probe leaked a context.
- Lucide v1 removed brand icons (no `Github`). The button uses `Star`.
- Dev only: React StrictMode + `AnimatePresence mode="popLayout"` can show a chat bubble twice in a stacked phone. Not reproducible in the production build.
- Git Bash rewrites args starting with `/` into Windows paths: pass route names without the slash to scripts.
- GSAP pins wrap the pinned element in a pin-spacer; the pinned node sits inside a React-owned wrapper div, so React never reconciles a node GSAP moved.
- The 3D field in the short tablet band was illegible when small and collided with the nav when zoomed; 3D is desktop-only.

## Tests
`e2e/smoke.spec.ts`: `/status` shows API status (moved from `/`); new landing test checks h1, primary action href, both story/trust headings, and no console errors.
