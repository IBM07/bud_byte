# BudByte design system (MASTER)

Source of truth for every BudByte screen: web, landing and, later, the desktop app. Page-specific overrides go in `pages/<page>.md`; where one exists, it wins over this file.
Code tokens: `apps/web/src/styles/tokens.css`. Keep the two in sync: change this file first, then the tokens.

Created 2026-11-17 with `ui-ux-pro-max` (`--design-system`, plus `color` and `typography` searches). The generated palette was rejected (grey primary, black text on teal) and replaced with the synthesis below. Every text colour was checked against all three surfaces at 4.5:1 or better.

## 1. Direction: "the highlighter"
BudByte is the friend who remembers for you. Its signature is a **highlighter swipe**: anything BudByte remembered, or wants you to notice right now, gets a soft lime highlighter mark that draws in from left to right. That is the one bold element. Everything else stays quiet so the mark carries meaning.
- **Low cognitive load.** One primary action per view. Short, kind copy. Show the next thing to do; everything else is one tap away.
- **Cool, calm surfaces.** Pale sage-grey paper, deep pine ink. Low stimulation for ADHD brains: no gradients, no glow, no busy texture.
- **Trust before magic.** Agent actions always show what will happen, the risk tier and an undo.
- Left-aligned reading layout; the content column caps at 720px so text stays under 80 characters.

**Revision note (2026-11-17).** The first draft (cream paper, Fraunces serif, terracotta accent) was rejected during the frontend-design review. That combination is the most common generic AI look, and nothing about it came from BudByte's subject. The highlighter comes straight from the subject: memory, notes, marking what matters.

## 2. Colour (semantic tokens only; no raw hex in components)
| Token | Light | Dark | Use |
|---|---|---|---|
| `bg` | #F2F4F0 | #0E1412 | Page (sage paper / night pine) |
| `surface` | #FBFCFA | #151D1A | Cards, sheets |
| `surface-2` | #E8ECE6 | #1E2824 | Wells, inputs, hover |
| `border` | #D9DFD7 | #27332E | Hairlines |
| `fg` | #17201C | #E9EFEB | Body text (≥13:1) |
| `fg-muted` | #59655F | #9AA8A1 | Secondary text (≥5:1) |
| `primary` | #1D5E52 | #7CCFBC | Pine: primary action, focus ring, links |
| `on-primary` | #FFFFFF | #0E1412 | Text on primary (7.6:1 / 10.2:1) |
| `primary-soft` | #DCEAE5 | #18332D | Primary tint backgrounds |
| `highlight` | #DDF07E | #3E4A12 | **Highlighter mark.** Background only, behind `fg` text (13:1 / 8:1). Never text colour, never large fills. |
| `success` | #2F6B3F | #86C79A | Done, T1 |
| `warning` | #8A5A00 | #E2B54A | Due soon, T2 |
| `danger` | #B3261E | #F28B82 | Overdue, destructive, T3 |
| `info` | #2C5E8A | #8DBBE3 | T0 automatic, neutral info |

Each semantic colour has a `-soft` tint for chip backgrounds. Never signal meaning with colour alone; always pair it with an icon or label.

**Risk tiers** (desktop actions): T0 `info` "Automatic", T1 `success` "Ask once", T2 `warning` "Ask every time", T3 `danger` "Disabled in v1".

## 3. Typography
- **Display: Bricolage Grotesque** (variable; `opsz` 12–96, `wdth` 75–100, `wght`). Headings and BudByte's greeting. Large sizes use high `opsz` and slightly condensed `wdth 90`, so headlines feel hand-set and friendly. Weights 600 to 750.
- **Body: Atkinson Hyperlegible Next** (variable). Built for legibility: distinct letterforms help tired and dyslexic readers. All UI text.
- **Mono: JetBrains Mono**, only for real machine data (activity-log ids, API keys). Never for decorative labels.
- Base size 17px, line-height 1.55. Scale (rem): 0.8125 · 0.9375 · 1 · 1.1875 · 1.4375 · 1.75 · 2.25 · 3 · 4. Sentence case everywhere: no all-caps labels, no eyebrow labels above headings.

## 4. Space, shape, depth
- 4px base grid (Tailwind default scale). Spacious density: sections 48 to 96px apart, cards padded 20 to 24px.
- Radii follow hierarchy: `sm` 6 (inputs), `md` 10 (buttons), `lg` 18 (cards), `xl` 28 (sheets, dialogs), `full` (chips, avatar). Don't use one radius for everything.
- Shadows are pine-tinted (`rgb(16 40 32 / x)`) and come in three levels: `sm` (resting card), `md` (hover / popover), `lg` (dialog). Dark mode uses borders plus a faint inner highlight instead of heavy shadows.
- Touch targets ≥ 44px; 8px minimum between targets.

## 5. Motion (tokens in `apps/web/src/lib/motion.ts` and CSS vars)
| Token | Value | Use |
|---|---|---|
| `duration-fast` | 120ms | Hover, press, toggles |
| `duration-base` | 200ms | Most enters, fades |
| `duration-slow` | 320ms | Sheets, route changes |
| `ease-out` | cubic-bezier(0.22, 1, 0.36, 1) | Enters |
| `ease-in` | cubic-bezier(0.4, 0, 1, 1) | Exits (exits run ~25% faster than enters) |
| `spring-snappy` | stiffness 520, damping 38 | Buttons, toggles, nav indicator |
| `spring-gentle` | stiffness 260, damping 30 | Cards, list reorder, layout |
| `spring-bouncy` | stiffness 420, damping 18 | Celebrations only (commitment done) |

Rules: animate only transform, opacity and (sparingly) filter. Use layout animations (FLIP) for list changes. Stagger list enters 40ms per item, capped at 6 items. Under reduced motion, every movement becomes a 120ms fade and feedback is never removed. Signature motion: the highlighter swipe (`background-size` from the left, 420ms, `ease-out`; the one paint-only exception to the transform/opacity rule, because a transform can't follow wrapped lines) on newly remembered items and the one thing that needs attention. Celebrations (a done tick with a bouncy spring) appear only when a commitment is completed, because positive reinforcement matters for ADHD users.

## 6. Components (shadcn on Radix, restyled with these tokens)
Button (primary / secondary / ghost / danger), Card, Chip (memory, commitment, tier), Input, Textarea, Dialog, Sheet, Tabs, Tooltip, Toast (with Undo), Skeleton, Switch, Avatar (BudByte's mark), Highlight (the swipe), EmptyState, ErrorState.

## 7. Voice
Second person and present tense. Kind, never nagging. "You said you'd call Sam today. Want me to set a 10-minute timer?" rather than "Overdue task: Call Sam". Error messages say what happened and what to do next.

## 8. Avoid
Cream + serif + terracotta (generic AI look), gradients and glows, all-caps eyebrow labels, `→` appended to buttons, emoji as icons (use Lucide), grey-on-grey text, spinners for content (use skeletons), red for anything that isn't danger, guilt-trip copy, more than one primary button per view, raw hex in components, animating width/height/top/left, decorative motion inside daily workflows.

## Pre-delivery checklist
- [ ] Contrast ≥ 4.5:1 for text, ≥ 3:1 for UI and focus in both themes
- [ ] Visible focus ring (2px `primary`, 2px offset) on every interactive element
- [ ] Keyboard-only path works; skip link present
- [ ] `prefers-reduced-motion` respected
- [ ] Empty, loading, error and success states designed
- [ ] Checked at 360, 768, 1024 and 1440px; no horizontal scroll
- [ ] Lucide icons only; icon-only buttons have `aria-label`
