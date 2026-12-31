# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

(Same React UI will later ship inside a Tauri Windows desktop app; Telegram is a first-class chat client.)

## Users
Forgetful, busy people, ADHD-leaning. They make promises in passing ("I'll call Sam tomorrow"), lose the thread mid-task, and step away from their Windows PC for hours at a time. Their job: not drop things, without having to maintain a system.

## Product Purpose
BudByte is a memory-first buddy agent. It remembers what you tell it (and what you said you'd do), follows up at the right moment with a kind nudge, offers to do the chore itself, and acts on your Windows PC with your approval. Success: fewer dropped commitments and less "where was I?" without the user doing upkeep.

## Positioning
A buddy for normal Windows people, not a power-user automation tool: it remembers for you, nudges you, and you can control everything (memory, to-dos, nudges, desktop actions) from Telegram on your phone while away from the PC. Risky actions always wait for your OK.

## Operating Context
- Web app screens: Today, Chat, To-dos, Memory, Approvals, Activity, Settings; sign-in + four-step onboarding.
- Telegram bot as remote control; a small tray program on the PC (Phase 6, in testing).
- Desktop actions carry a risk tier: T0 automatic, T1 ask once, T2 ask every time, T3 disabled in v1.

## Capabilities and Constraints
- Pre-launch. Backend (auth, LLM gateway, memory) not live yet; the web app runs on typed preview data.
- Free for users, no credit card; hosted on free tiers. Open source (MIT), solo developer, repo `IBM07/bud_byte`.
- Launch scope is narrow: browser/file/system actions plus a few approved actions. Never claim it "controls your entire desktop".
- Undecided: pricing beyond free, waitlist/email capture (no endpoint yet).

## Brand Commitments
- Name: BudByte. Mark: pine speech bubble with a lime highlighter stroke (`apps/web/src/components/shell/logo.tsx`).
- Voice: second person, present tense, kind, never nagging or guilt-tripping.
- Visual system already established: "the highlighter" (`design-system/budbyte/MASTER.md`).

## Evidence on Hand
- The working preview app itself and its seed data (`apps/web/src/lib/data/seed.ts`).
- No users, testimonials, metrics, press or customer logos exist. Do not fabricate any; demos must be labelled as demos.

## Product Principles
1. Remember so the user doesn't have to: zero upkeep.
2. Kind follow-through over nagging; celebrate done.
3. Trust before magic: every action shows what will happen, its risk, and an undo or log.
4. The phone is a first-class remote, not an afterthought.
5. Low cognitive load: one next thing at a time.

## Accessibility & Inclusion
WCAG 2.2 AA, full keyboard support, reduced-motion respected (movement becomes fades, feedback stays), 44px targets, legible type for tired and dyslexic readers. Users may be neurodivergent: avoid overstimulation in daily workflows.
