# 4. Older leftovers

## Must happen before real users
- [ ] Separate production Redis: [../services/upstash.md](../services/upstash.md).
- [ ] Dev database without production data: [../services/neon.md](../services/neon.md), Dev branch.

## Phase 5 and landing
- [ ] Phase 5 [ticket 14](../../.scratch/phase-5-ui/issues/14-quality-pass.md), UI quality pass (axe, Lighthouse, unit tests, board auto-scroll). Owner picks: now or Phase 8.
- [ ] PR #11 (`feat/ui-quality-pass`) holds part of that work, conflicts with `main`, and touches screens Phase 4 changed. Rebase or close.
- [ ] Landing polish, optional: jagged phone edges, reduced-motion control bar, dark-mode sticky notes, Lighthouse re-run ([known issues](../status/known-issues.md), `.scratch/landing-3d-story/issues/08-caption-bar-and-review.md`).

## Setup and tidying
- [ ] Phase 2 [ticket 14](../../.scratch/phase-2-auth-gateway-chat/issues/14-provider-keys.md): optional provider and Langfuse keys. Overlaps with [02](02-ai-providers-and-quota.md).
- [ ] Sentry on production, optional: [../services/observability.md](../services/observability.md).
- [ ] Secret-scan false positive on `services/api/tests/test_logging.py`: add a `.gitleaksignore` entry.
- [ ] Leftover local git state, not checked for unmerged work: a worktree on `docs/landing-closeout`, one stash ("hook ask fix"), and old local branches. Look before deleting, and ask the owner.
