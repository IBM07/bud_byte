/**
 * Board rules for to-dos: which column a to-do sits in, and what "move it to X"
 * means for its due date. Pure functions so the board, the keyboard menu and (later)
 * Telegram buttons all agree.
 *
 * Times use the browser's clock and zone. In preview that matches the user's zone;
 * once real accounts exist the server sends the zone and these take it as a parameter.
 */
import type { Commitment } from "@/lib/data/types";

export type Column = "today" | "upcoming" | "done";
export type MoveTarget = "today" | "tomorrow" | "next-week" | "no-date" | "done";

export const COLUMNS: { id: Column; title: string; empty: string }[] = [
  { id: "today", title: "Today", empty: "Nothing due today. Drag a to-do here to do it today." },
  { id: "upcoming", title: "Upcoming", empty: "Nothing coming up. Drag a to-do here to push it to tomorrow." },
  { id: "done", title: "Done", empty: "Finished to-dos land here. Drag one here to mark it done." },
];

export const TARGET_LABEL: Record<MoveTarget, string> = {
  today: "Today",
  tomorrow: "Tomorrow",
  "next-week": "Next week",
  "no-date": "No date",
  done: "Done",
};

/** Where a drop on each column sends the to-do. */
export const COLUMN_TARGET: Record<Column, MoveTarget> = { today: "today", upcoming: "tomorrow", done: "done" };

function endOfDay(now: number) {
  const d = new Date(now);
  d.setHours(23, 59, 59, 999);
  return d.getTime();
}

export function columnOf(todo: Commitment, now: number): Column {
  if (todo.status === "done") return "done";
  if (todo.status !== "snoozed" && todo.dueAt && new Date(todo.dueAt).getTime() <= endOfDay(now)) return "today";
  return "upcoming";
}

type Patch = Pick<Commitment, "dueAt" | "status" | "completedAt">;

/** The new due date and status for a move. Keeps the to-do's time of day where it can. */
export function planMove(todo: Commitment, target: MoveTarget, now: number): Patch {
  if (target === "done") return { dueAt: todo.dueAt, status: "done", completedAt: new Date(now).toISOString() };
  if (target === "no-date") return { dueAt: null, status: "open", completedAt: null };

  const original = todo.dueAt ? new Date(todo.dueAt) : null;
  const at = (daysAhead: number) => {
    const d = new Date(now);
    d.setDate(d.getDate() + daysAhead);
    d.setHours(original?.getHours() ?? 9, original?.getMinutes() ?? 0, 0, 0);
    return d;
  };

  let due = at(target === "today" ? 0 : target === "tomorrow" ? 1 : 7);
  if (target === "today" && due.getTime() <= now) {
    // Its usual time has passed: the next full hour, but never past 23:00.
    due = new Date(now);
    due.setHours(Math.min(due.getHours() + 1, 23), 0, 0, 0);
  }
  return { dueAt: due.toISOString(), status: "open", completedAt: null };
}

/** Today and Upcoming by due time (no date last); Done by most recently finished. */
export function sortForColumn(column: Column) {
  return (a: Commitment, b: Commitment) =>
    column === "done"
      ? (b.completedAt ?? "").localeCompare(a.completedAt ?? "")
      : (a.dueAt ?? "￿").localeCompare(b.dueAt ?? "￿");
}
