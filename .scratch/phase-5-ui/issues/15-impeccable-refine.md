Status: claimed
Type: feature
Blocked by: 01-12
Acceptance: landing page (ticket 13) built to design-system/budbyte/pages/landing.md; every app screen polished with impeccable (polish/animate/harden); screenshots of every route at 360/768/1024/1440 in light AND dark, readable; `just check` + `just e2e` green; Lighthouse >= 95 on `/`; three/gsap chunks absent from app routes.

# Refine the whole web UI with the impeccable skill

Requested 2026-11-28: "use impeccable to refine the entire UI ... animations, 3D, GSAP, Framer ... smoothest in the world". Approved plan: `C:\Users\Ibrahim Aejaz\.claude\plans\pasted-content-id-bbf2-name-crystalline-perlis-of-597d6f7d-e6d6-453d-bcd8-9c82905abc83.md`.
Absorbs ticket 13 (landing) and feeds ticket 14 (quality pass).

## Decisions (user, 2026-11-28)
- Install impeccable from upstream `pbakaus/impeccable` after review (see `docs/agents/impeccable.md`).
- Spectacle on the landing page (Persuade mode); precision polish in the app (Operate mode). No 3D or decoration in daily workflows (MASTER.md calm rules stay).
- Packages delegated to Claude: chose `gsap`, `lenis`, `three` (+ `@types/three`). Landing only, lazy-loaded. (`@react-three/fiber`, `drei`, `@gsap/react` were tried and removed; see decisions.md.)
- Landing primary action: **Try the preview** (`/sign-in`); secondary Star on GitHub.
- Proof: live scripted demos, labelled "Demo". No testimonials, stats or logos (none exist).
- Structure: **A, "One forgetful day"** (3D paper-scrap hero, then a pinned scroll clock through five beats on a phone mock).
- Must be responsive on mobile/tablet/desktop and readable in dark + light (user, 2026-11-28).

## Work log
- [x] Skill reviewed + installed to `.claude/skills/impeccable/` (v4.11.1, engine 0.1.31).
- [x] Memory: `feedback-use-impeccable`, docs rule broadened.
- [x] `PRODUCT.md` (impeccable init) written from confirmed facts.
- [x] Landing surface brief + direction contract: `design-system/budbyte/pages/landing.md`.
- [x] Landing tokens `--drench*`, `--paper*` in `apps/web/src/styles/tokens.css` (+ globals.css mapping).
- [x] Landing components in `apps/web/src/components/landing/` (implementation doc: `docs/frontend/landing.md`).
- [x] `/status` page takes over the API status card; smoke e2e moved + new landing e2e.
- [x] App screen audit (9 routes x 360/1440 x light/dark: 0 overflow, 0 console errors) and Operate-mode polish: themed browser surfaces, scroll-edge fades, theme-switch View Transition, faster route transition.
- [x] Verify: typecheck, lint, build, 43/43 e2e; screenshots both themes x 4 widths; reduced motion; keyboard; GPU perf probe; bundle check. Lighthouse NOT run (tool not installed).
- [x] Finish review (in-thread fallback: the skill's reviewer agent isn't available here) → fix → verdict ship (scoped to the 2 fixes).
- [x] DESIGN.md + `.impeccable/design.json` (impeccable document) mirroring MASTER.md.
- [x] Status docs, tickets 13/14, memory.
- [ ] /code-review + /security-review, commit (no push).

## Comments
- 2026-11-28: the impeccable launcher (`impeccable.cmd context`, downloads a checksum-verified engine binary) was refused by the auto-mode permission classifier. Following the skill's documented "launcher unavailable" fallback: no `shot`, `detect`, `concept-seed`, `surface-brief`, `first-viewport` commands; screenshots via Playwright; the surface brief lives in `design-system/budbyte/pages/landing.md` instead of `.impeccable/surfaces/`. The user can allow it later (see docs/agents/impeccable.md).
- 2026-11-28: copy constraint found in `apps/web/src/lib/tiers.ts`: sending, deleting and paying are T3 "Blocked". The landing story therefore shows a T2 "Review carefully" approval (fill a form), never "send a file".
- 2026-11-28: Finish review (inline): disposition fix → (1) contract FIRST VIEWPORT mobile clause updated with evidence, (2) the trust ladder marks "Review carefully" (the tier shown at 14:21) and the heading mark was removed to keep one mark per viewport. Verdict pass: both resolved, no regressions → ship (scoped to these fixes).
- 2026-11-28: perf. R3F version: 905 KB raw three, 388 ms long task. Plain three.js rewrite: 526 KB, textures built one per frame, loop stops off screen; on the real GPU the landing has 0 load long tasks, CLS 0. Default headless runs use SwiftShader (software WebGL), so use the GPU flags for perf numbers.
