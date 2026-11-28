Status: done
Type: feature
Blocked by: 03, 04
Acceptance: search + filter, strength shown as opacity, pin/forget with undo, profile editor with diff view

# Memory browser

Route `/memory`. Files: `apps/web/src/app/(app)/memory/` (page, memory-view, memory-list, profile-panel), `components/ui/diff-view.tsx`, `lib/diff.ts`.

## Comments
- 2026-11-18 done.
  - Memories tab: search with highlighter-marked matches; filter radios (All, Pinned, kinds, Unverified) with counts; pinned first then by strength; strength = text opacity (0.6 to 1) + 5-bar meter + word; pin (aria-pressed), inline edit (Enter saves, Esc cancels), forget with Undo that restores position; layout animations on filter/forget.
  - Profile tab: BudByte's suggestion as a diff with Accept / Keep as is (Undo on accept); "Edit profile" then "Review changes" diff then Save (Undo); history list with per-revision diff (native details/summary).
  - Diff view: additions use the highlighter, removals struck through, icons + sr-only "Added:/Removed:" so meaning never relies on colour.
  - Mobile: filter chips scroll in one row; card actions move under the text.
  - e2e: `apps/web/e2e/memory.spec.ts` (7 tests). Screenshots: `docs/screenshots/phase-5/memory-*.png`, `memory-profile-*.png`.
  - Preview limits: substring search only (semantic search arrives in Phase 3).
