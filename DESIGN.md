---
name: BudByte
description: The buddy that remembers for you. Calm sage-and-pine surfaces, one lime highlighter mark for what matters.
colors:
  sage-paper: "#f2f4f0"
  surface: "#fbfcfa"
  surface-well: "#e8ece6"
  hairline: "#d9dfd7"
  pine-ink: "#17201c"
  ink-muted: "#59655f"
  pine: "#1d5e52"
  on-pine: "#ffffff"
  pine-soft: "#dceae5"
  highlighter-lime: "#ddf07e"
  success: "#2f6b3f"
  warning: "#8a5a00"
  danger: "#b3261e"
  info: "#2c5e8a"
  drench: "#1d5e52"
  on-drench-muted: "#cfe3dc"
  paper-scrap: "#fffef8"
  night-pine: "#0e1412"
  night-surface: "#151d1a"
  night-ink: "#e9efeb"
  night-pine-accent: "#7ccfbc"
  night-highlighter: "#3e4a12"
typography:
  display:
    fontFamily: "Bricolage Grotesque, ui-sans-serif, system-ui, sans-serif"
    fontSize: "3rem"
    fontWeight: 700
    lineHeight: 1.12
    letterSpacing: "-0.015em"
  display-landing:
    fontFamily: "Bricolage Grotesque, ui-sans-serif, system-ui, sans-serif"
    fontSize: "6rem"
    fontWeight: 700
    lineHeight: 0.98
    letterSpacing: "-0.02em"
  body:
    fontFamily: "Atkinson Hyperlegible Next, ui-sans-serif, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.55
  mono:
    fontFamily: "JetBrains Mono, ui-monospace, monospace"
    fontSize: "0.875rem"
rounded:
  sm: "6px"
  md: "10px"
  lg: "18px"
  xl: "28px"
  full: "9999px"
spacing:
  base: "4px"
  card: "20px"
  section: "48px"
  section-landing: "96px"
components:
  button-primary:
    backgroundColor: "{colors.pine}"
    textColor: "{colors.on-pine}"
    rounded: "{rounded.md}"
    height: "44px"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.pine-ink}"
    rounded: "{rounded.md}"
    height: "44px"
  card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.lg}"
    padding: "20px"
  chip:
    backgroundColor: "{colors.surface-well}"
    textColor: "{colors.ink-muted}"
    rounded: "{rounded.full}"
  highlight-mark:
    backgroundColor: "{colors.highlighter-lime}"
    textColor: "{colors.pine-ink}"
---

# Design System: BudByte

> **Source of truth:** `design-system/budbyte/MASTER.md` (approved 2026-11-17), with page overrides in `design-system/budbyte/pages/`. Code tokens: `apps/web/src/styles/tokens.css` and `apps/web/src/lib/motion.ts`. This file mirrors them in the portable DESIGN.md format for tools; when they disagree, MASTER.md wins and this file gets regenerated. Machine-only extras (shadows, motion) are in `.impeccable/design.json`. Written 2026-11-28 by impeccable `document`, from qualitative decisions already confirmed in MASTER.md.

## Overview
**Creative North Star: "The Highlighter."** BudByte is the friend who remembers for you. Anything it remembered, or wants you to notice right now, gets a soft lime highlighter mark that swipes in from the left. That is the one loud thing; everything else stays quiet so the mark carries meaning. Calm, cool, low-stimulation surfaces suit tired and ADHD brains. Trust comes before magic: every agent action shows what will happen, its risk tier and an undo.

Anti-references: cream + serif + terracotta (the generic AI look), neon on black, gradients and glow, all-caps eyebrow labels.

## Colors
### Primary
- **Pine** (`pine` #1D5E52 light / #7CCFBC dark): primary action, focus ring, links. White on pine 7.6:1.
### Signature
- **Highlighter lime** (`highlighter-lime` #DDF07E light / #3E4A12 dark): background only, behind ink text (13:1 / 8:1). Never text colour, never a large fill.
### Neutral
- **Sage paper** page, **surface** cards, **surface-well** inputs and hover; **pine ink** body text (13:1 or better); **ink muted** secondary text (5:1 or better). Dark mode: night pine, night surface, night ink.
### Semantic
Success, warning, danger, info, each with a `-soft` chip tint, always paired with an icon or label. Risk tiers: T0 info "Automatic", T1 success/info "Low risk", T2 warning "Review carefully", T3 danger "Blocked".
### Named Rules
- **One mark per viewport.** The lime mark is reserved for what BudByte remembered or the single thing that needs attention now.
- **Landing only:** a full-bleed 3D office behind the whole page, with words on **paper cards** (grain, a warm edge, a slight tilt; no tape) docked at the bottom like a caption; the page mood (sage day, pine night, golden hour) is the colour. **Paper scraps** (`paper-scrap`) are the 3D thoughts. Never inside the app. Brief: `design-system/budbyte/pages/landing.md`.

## Typography
- **Display: Bricolage Grotesque** (variable `opsz`, `wdth`): headings, set condensed (`wdth` 82 to 90) at high `opsz`. Weights 600 to 750.
- **Body: Atkinson Hyperlegible Next**: all UI text, 17px base, line-height 1.55. Chosen for distinct letterforms that help tired and dyslexic readers.
- **Mono: JetBrains Mono**: only real machine data (ids, keys, commands).
### Hierarchy
Scale (rem): 0.8125 · 0.9375 · 1 · 1.1875 · 1.4375 · 1.75 · 2.25 · 3 · 4; landing display up to 6. Sentence case everywhere; balanced headings, pretty-wrapped paragraphs; tabular numerals for times and counts.

## Layout
4px grid. App reading column caps at 720px (wide boards at 1152px); landing at 1152px. Sections 48 to 96px apart, cards padded 20 to 24px. Responsive from 360px to ultrawide: app = left rail (md+) or bottom tab bar + More sheet (phones); landing = one scroll story over a fixed 3D scene with cards in a bottom caption band (30% of the height, 34% on phones, 45% for tall cards; side column on landscape phones up to 480px high), stacked with stills under reduced motion. Touch targets 44px or more.

## Elevation & Depth
Layered and quiet. Pine-tinted shadows (`rgb(16 40 32 / x)`) in three steps: sm for resting cards, md for hover and popovers, lg for dialogs. Dark mode uses hairline borders plus a faint inner top highlight instead of heavy shadows. Real 3D appears only on the landing page (a full-bleed toon-shaded office, three.js), never in workflows.

## Shapes
Radii follow hierarchy: sm 6 (inputs), md 10 (buttons), lg 18 (cards), xl 28 (sheets, dialogs), full (chips, avatar). The highlighter mark has a hand-drawn uneven radius (0.3em 0.15em 0.35em 0.2em) and follows wrapped lines.

## Components
Buttons (primary / secondary / ghost / danger; press scales to 0.97), Card, Chip, Input, Dialog, Sheet, Tabs, Toast with Undo, Skeleton, Switch, ThemeToggle (circular reveal from the pressed control), FilterPills (sliding pill; edge fades when scrollable), Highlight (the swipe), EmptyState, ErrorState. Built on shadcn/Radix with these tokens. Motion: Motion springs (snappy 520/38, gentle 260/30, bouncy 420/18 for celebrations only), durations 120 / 200 / 320 / 420 ms, exits faster than enters; reduced motion turns movement into 120ms fades and never removes feedback.

## Do's and Don'ts
- Do mark only what BudByte remembered or the one thing that needs attention.
- Do keep one primary action per view, and kind, second-person copy.
- Do theme browser surfaces (selection, caret, checkboxes, scrollbars) from the palette.
- Don't use gradients, glow, glass as decoration, all-caps eyebrows, emoji icons, or red for anything but danger.
- Don't animate width/height/top/left; use transforms, FLIP or View Transitions.
- Don't put decorative motion or 3D inside daily workflows; that belongs to the landing page.
