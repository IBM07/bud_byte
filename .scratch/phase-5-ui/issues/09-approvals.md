Status: done
Type: feature
Blocked by: 03, 04
Acceptance: each request shows what will happen, risk tier, approve/deny, expiry countdown; list animates on resolve

# Approvals inbox

Route `/approvals`. Files: `apps/web/src/app/(app)/approvals/` (page, approval-list), `lib/tiers.ts`, `components/ui/tier-badge.tsx`, `getApprovals()`.

## Comments
- 2026-11-18 done.
  - Card: tier badge, summary, What happens (mono detail + tier meaning), Where, Why. Countdown ticks from the server's `now` (no hydration mismatch), bar uses scaleX (transform-only), sr-only text changes per minute.
  - Approve / Deny with optimistic removal + rollback; Deny has Undo; T1 "Always allow" checkbox. Expired state: buttons replaced by "Ask again in Chat" + Dismiss.
  - "Decided just now" list with outcome chips; link to Activity.
  - e2e: `apps/web/e2e/approvals.spec.ts` (4 tests, fake clock for expiry). Screenshots: `docs/screenshots/phase-5/approvals-*.png`.
  - Known gap: nav badge count is server-rendered and doesn't update until reload.
