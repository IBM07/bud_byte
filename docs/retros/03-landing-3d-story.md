# Retro: landing page 3D story ("The Day Alex Forgot")

2026-12-12. Side track between phases, built 2026-12-09 to 12, live in PR #13 (`bbc86b8`). Record: `.scratch/landing-3d-story/` (tickets 01-08, overnight log, morning report).

| What happened | Why | Fix |
|---|---|---|
| The owner's first look on a phone found cards in the middle of the picture, twice (side column, then floating card and pager) | Layout was judged on desktop screenshots; phone screenshots came late | Caption bar; `story-layout.spec.ts` checks six screen shapes. Show phone frames in every review, not only desktop |
| Mobile Lighthouse "dropped" to 57-69 and cost an A/B rebuild to disprove | Lighthouse ran while the PC was busy (builds, other sessions) | Rule in decisions.md and landing.md: compare builds side by side, several runs each |
| Another session committed a checkpoint and added props in the same worktree overnight | Two sessions shared `C:/cabal-wt/landing-3d` without knowing | Check file times and the agent list before editing a shared worktree; one session per worktree |
| Ten bugs reached code review, six important (error page when 3D fails, wheel trapped in tall cards, landing font size leaking to sign-in, reduced-motion rail wrong, approval result unseen, monitor banner skipped) | Tests drove the happy path in one browser with GPU; nothing tested failure, client-side navigation away, or reduced motion beyond focus | `story-robustness.spec.ts` covers them. Run `/code-review` before asking for the owner's final look, not after |
| The full local e2e suite failed two app tests every run | 4 workers starve the single Next server at 116 tests | Run as CI does: `CI=1 ... --workers=2` (landing.md, known-issues.md) |
| `pnpm lint` failed on Playwright's report folder | ESLint reads `apps/web/playwright-report/` bundles | Delete it before lint; worth an ESLint ignore entry |
| CI on `main` turned red after PR #12 | The secret scan flagged an invented test token; the PR scan had passed | `.gitleaksignore` entry, open in urgent.md |
| CodeRabbit and Sourcery did not review PR #13 | Under 10 stars; diff over 150,000 characters | Local reviews stay the gate; smaller PRs per round would let Sourcery run |
| The docs fell behind the code across the rounds (stale Lighthouse numbers, SVG fallback, test counts) | Updates went into the morning report, not the source-of-truth docs | Update `docs/frontend/landing.md`, ADR and status files in the same round as the change |
