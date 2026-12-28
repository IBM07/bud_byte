/**
 * Rules for to-dos: which column one sits in, what "move it to X" means, how a repeat reads, and
 * which API calls turn one state into another. Pure, and always in the user's own time zone.
 */
import type { Commitment, RepeatRule } from "./data/types";
import { formatDay, formatTime } from "./format.ts";
import { addDays, clockOf, dayOf, momentOf, weekdayOf } from "./zoned.ts";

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

/** The parts of a to-do a screen can change. */
export type Editable = Pick<Commitment, "title" | "dueAt" | "dueKind" | "recurrence" | "status" | "snoozedUntil">;

/** When it asks for attention: the end of a snooze, else the due date. */
const attentionAt = (t: Editable) => (t.status === "snoozed" ? t.snoozedUntil : t.dueAt);

export function columnOf(todo: Editable, now: number, timeZone: string): Column {
  if (todo.status === "done") return "done";
  const at = attentionAt(todo);
  return at && dayOf(Date.parse(at), timeZone) <= dayOf(now, timeZone) ? "today" : "upcoming";
}

/** A date-only to-do is late once its day is over; a timed one as soon as its time passes. */
export function isOverdue(todo: Editable, now: number, timeZone: string): boolean {
  if (todo.status !== "open" || !todo.dueAt) return false;
  const due = Date.parse(todo.dueAt);
  return todo.dueKind === "date" ? dayOf(due, timeZone) < dayOf(now, timeZone) : due < now;
}

/** "Tomorrow, 9 am", "Fri 2 Jan", "6 pm" or "Any time today". */
export function dueText(todo: Pick<Commitment, "dueAt" | "dueKind">, now: number, timeZone: string, showDay = true): string | null {
  if (!todo.dueAt) return null;
  const day = formatDay(todo.dueAt, timeZone, now);
  if (todo.dueKind === "date") return day === "Today" ? "Any time today" : day;
  const time = formatTime(todo.dueAt, timeZone);
  return showDay || day !== "Today" ? `${day}, ${time}` : time;
}

type Move = Pick<Commitment, "dueAt" | "dueKind" | "recurrence" | "status" | "snoozedUntil" | "completedAt">;

/** The state after a move. A timed to-do keeps its time of day; any other stays date-only. */
export function planMove(todo: Commitment, target: MoveTarget, now: number, timeZone: string): Move {
  const { dueAt, dueKind, recurrence } = todo;
  if (target === "done") {
    return { dueAt, dueKind, recurrence, status: "done", snoozedUntil: null, completedAt: new Date(now).toISOString() };
  }
  const open = { status: "open", snoozedUntil: null, completedAt: null } as const;
  if (target === "no-date") return { dueAt: null, dueKind: "none", recurrence: null, ...open };

  const day = addDays(dayOf(now, timeZone), target === "today" ? 0 : target === "tomorrow" ? 1 : 7);
  if (dueKind !== "datetime" || !dueAt) {
    return { dueAt: new Date(momentOf(day, "00:00", timeZone)).toISOString(), dueKind: "date", recurrence, ...open };
  }
  let due = momentOf(day, clockOf(Date.parse(dueAt), timeZone), timeZone);
  if (target === "today" && due <= now) {
    // Its usual time has passed: the next full hour, but never past 23:00.
    const hour = Math.min(Number(clockOf(now, timeZone).slice(0, 2)) + 1, 23);
    due = momentOf(day, `${String(hour).padStart(2, "0")}:00`, timeZone);
  }
  return { dueAt: new Date(due).toISOString(), dueKind, recurrence, ...open };
}

/** Today and Upcoming by due time (no date last); Done by most recently finished. */
export function sortForColumn(column: Column) {
  return (a: Commitment, b: Commitment) =>
    column === "done"
      ? (b.completedAt ?? "").localeCompare(a.completedAt ?? "")
      : (attentionAt(a) ?? "\uffff").localeCompare(attentionAt(b) ?? "\uffff");
}

// --- Repeats -------------------------------------------------------------------------------

export type RepeatChoice = "none" | RepeatRule["freq"];

const DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

function ordinal(n: number): string {
  const tail = n % 100 >= 11 && n % 100 <= 13 ? "th" : (["th", "st", "nd", "rd"][n % 10] ?? "th");
  return `${n}${tail}`;
}

/** The rule for a choice on a given day. Several weekdays set in chat survive unless the day moves off them. */
export function ruleFor(choice: RepeatChoice, day: string, clock: string | null, current: RepeatRule | null): RepeatRule | null {
  const time = clock ? { time: clock } : {};
  if (choice === "none") return null;
  if (choice === "weekly") {
    const weekday = weekdayOf(day);
    const days = current?.freq === "weekly" && current.days?.includes(weekday) ? current.days : [weekday];
    return { freq: "weekly", days, ...time };
  }
  if (choice === "monthly") return { freq: "monthly", day_of_month: Number(day.slice(8)), ...time };
  return { freq: choice, ...time };
}

export function repeatText(rule: RepeatRule): string {
  if (rule.freq === "daily") return "Every day";
  if (rule.freq === "weekdays") return "Every weekday";
  if (rule.freq === "monthly") return `Monthly on the ${ordinal(rule.day_of_month ?? 1)}`;
  return `Every ${new Intl.ListFormat("en-GB").format((rule.days ?? []).map((d) => DAY_NAMES[d]))}`;
}

const sameRule = (a: RepeatRule | null, b: RepeatRule | null) => {
  const key = (r: RepeatRule | null) => (r ? JSON.stringify([r.freq, r.days ?? null, r.day_of_month ?? null, r.time ?? null]) : "");
  return key(a) === key(b);
};

// --- Saving --------------------------------------------------------------------------------

/** The PATCH bodies that take a to-do from one state to another, in order. Empty: nothing changed. */
export function changesBetween(from: Editable, to: Editable): Record<string, unknown>[] {
  const calls: Record<string, unknown>[] = [];
  if (from.status === "done" && to.status !== "done") calls.push({ status: "open" });

  const edit: Record<string, unknown> = {};
  if (from.title !== to.title) edit.title = to.title;
  // Setting a due date is also what ends a snooze, even when the date stays the same.
  const moved = from.dueAt !== to.dueAt || from.dueKind !== to.dueKind || (from.status === "snoozed" && to.status === "open");
  if (moved) Object.assign(edit, { due_at: to.dueAt, due_kind: to.dueKind });
  if (!sameRule(from.recurrence, to.recurrence)) edit.recurrence = to.recurrence;
  if (Object.keys(edit).length > 0) calls.push(edit);

  if (to.status === "snoozed" && (from.status !== "snoozed" || moved)) calls.push({ snoozed_until: to.snoozedUntil });
  if (to.status === "done" && from.status !== "done") calls.push({ status: "done" });
  return calls;
}
