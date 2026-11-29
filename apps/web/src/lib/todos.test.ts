import { describe, expect, it } from "vitest";

import type { Commitment } from "@/lib/data/types";

import { columnOf, planMove, sortForColumn } from "./todos";

// Local-time dates, so the tests hold in any time zone (the board uses the browser's zone).
const at = (day: number, hour: number, minute = 0) => new Date(2026, 10, day, hour, minute).getTime();
const iso = (day: number, hour: number, minute = 0) => new Date(at(day, hour, minute)).toISOString();
const NOW = at(29, 14); // 29 Nov, 2 pm

const todo = (over: Partial<Commitment> = {}): Commitment => ({
  id: "t1",
  title: "Call Sam",
  context: null,
  dueAt: null,
  status: "open",
  source: "web",
  quote: null,
  completedAt: null,
  ...over,
});

describe("columnOf", () => {
  it("puts anything due by tonight (or overdue) in Today", () => {
    expect(columnOf(todo({ dueAt: iso(29, 23, 30) }), NOW)).toBe("today");
    expect(columnOf(todo({ dueAt: iso(27, 9) }), NOW)).toBe("today");
  });

  it("puts later, undated and snoozed to-dos in Upcoming", () => {
    expect(columnOf(todo({ dueAt: iso(30, 0, 5) }), NOW)).toBe("upcoming");
    expect(columnOf(todo(), NOW)).toBe("upcoming");
    expect(columnOf(todo({ dueAt: iso(29, 9), status: "snoozed" }), NOW)).toBe("upcoming");
  });

  it("puts done to-dos in Done whatever their date", () => {
    expect(columnOf(todo({ dueAt: iso(29, 9), status: "done" }), NOW)).toBe("done");
  });
});

describe("planMove", () => {
  it("keeps the time of day when moving to tomorrow or next week", () => {
    const t = todo({ dueAt: iso(29, 18, 30) });
    expect(planMove(t, "tomorrow", NOW).dueAt).toBe(iso(30, 18, 30));
    expect(planMove(t, "next-week", NOW).dueAt).toBe(new Date(2026, 11, 6, 18, 30).toISOString());
  });

  it("defaults an undated to-do to 9 am", () => {
    expect(planMove(todo(), "tomorrow", NOW).dueAt).toBe(iso(30, 9));
  });

  it("moves to the next full hour today when its usual time has passed", () => {
    expect(planMove(todo({ dueAt: iso(28, 9) }), "today", NOW).dueAt).toBe(iso(29, 15));
    expect(planMove(todo({ dueAt: iso(28, 9) }), "today", at(29, 23, 40)).dueAt).toBe(iso(29, 23));
  });

  it("reopens a snoozed or done to-do", () => {
    const patch = planMove(todo({ status: "done", completedAt: iso(28, 10) }), "tomorrow", NOW);
    expect(patch).toMatchObject({ status: "open", completedAt: null });
  });

  it("marks done with the move time and keeps the due date", () => {
    expect(planMove(todo({ dueAt: iso(29, 9) }), "done", NOW)).toEqual({
      dueAt: iso(29, 9),
      status: "done",
      completedAt: new Date(NOW).toISOString(),
    });
  });

  it("clears the date for No date", () => {
    expect(planMove(todo({ dueAt: iso(29, 9) }), "no-date", NOW)).toEqual({ dueAt: null, status: "open", completedAt: null });
  });
});

describe("sortForColumn", () => {
  it("orders by due time with undated last, and Done by latest finished", () => {
    const a = todo({ id: "a", dueAt: iso(30, 9) });
    const b = todo({ id: "b", dueAt: null });
    const c = todo({ id: "c", dueAt: iso(29, 9) });
    expect([a, b, c].sort(sortForColumn("upcoming")).map((t) => t.id)).toEqual(["c", "a", "b"]);

    const d1 = todo({ id: "d1", status: "done", completedAt: iso(28, 9) });
    const d2 = todo({ id: "d2", status: "done", completedAt: iso(29, 9) });
    expect([d1, d2].sort(sortForColumn("done")).map((t) => t.id)).toEqual(["d2", "d1"]);
  });
});
