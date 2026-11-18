Status: done
Type: feature
Blocked by: 03, 04
Acceptance: Today/Upcoming/Done columns, drag to reschedule with layout animation, keyboard alternative

# Commitments board

Route `/todos`. Files: `apps/web/src/app/(app)/todos/` (page, todo-board), `lib/todos.ts` (column + move rules), `getTodos()`, `actions.updateCommitment`.

## Comments
- 2026-11-18 done.
  - Columns from `columnOf()`: done, open/overdue due by end of today, everything else (later, no date, snoozed) in Upcoming.
  - Drag: Motion `drag` with `useDragControls` from a grip (touch-none, preventDefault on press), drop target found with `elementsFromPoint`, highlighted while hovering; `layoutId` animates the card into its new column; `dragSnapToOrigin` when dropped nowhere.
  - Keyboard alternative: Radix DropdownMenu "Move" per card. Live-region announcement + Undo toast for every move.
  - Layout: `data-wide` opt-in widens the page; 3 columns at xl, stacked below.
  - e2e: `apps/web/e2e/todos.spec.ts` (4 tests incl. a real pointer drag). Screenshots: `docs/screenshots/phase-5/todos-*.png`.
  - Follow-ups (ticket 14): edge auto-scroll while dragging on phones.
