Status: done
Type: feature
Blocked by: 03, 04
Acceptance: chronological action log grouped by day, filter by type, tier badges

# Activity log

Route `/activity`. Files: `apps/web/src/app/(app)/activity/` (page, activity-log), `components/ui/filter-pills.tsx`, `getActivity()`.

## Comments
- 2026-11-18 done.
  - Day groups keyed in the user's zone; timeline rail; kind icon + sr-only kind label; tier badge, outcome chip, channel.
  - Filters via shared `FilterPills` (roving tabindex, arrow/Home/End keys, sliding pill); Memory refactored onto it.
  - Entry titles use the body font (display face crammed at this size and ligated `--` into a dash).
  - e2e: `apps/web/e2e/activity.spec.ts` (3 tests incl. arrow keys). Screenshots: `docs/screenshots/phase-5/activity-*.png`.
