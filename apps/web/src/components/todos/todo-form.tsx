"use client";

import { Trash2 } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import type { Commitment } from "@/lib/data/types";
import { repeatText, ruleFor, type RepeatChoice } from "@/lib/todos";
import { clockOf, dayOf, momentOf } from "@/lib/zoned";

export type TodoEdit = Pick<Commitment, "title" | "dueAt" | "dueKind" | "recurrence">;

const field =
  "min-h-11 w-full min-w-0 rounded-md border border-border bg-bg px-3 outline-none focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-primary/25";

/** Title, day, time and repeat of one to-do. Used by the board, "Add a to-do" and the chips in chat. */
export function TodoForm({
  initial,
  timeZone,
  submitLabel,
  titleLabel,
  showRepeat = true,
  onSubmit,
  onRemove,
}: {
  initial: TodoEdit;
  timeZone: string;
  submitLabel: string;
  titleLabel: string;
  /** Off where the to-do's repeat isn't known, so it can't be wiped by accident. */
  showRepeat?: boolean;
  onSubmit: (edit: TodoEdit) => void;
  onRemove?: () => void;
}) {
  const id = useId();
  const due = initial.dueAt ? Date.parse(initial.dueAt) : null;
  const [title, setTitle] = useState(initial.title);
  const initialDay = due === null ? "" : dayOf(due, timeZone);
  const initialClock = due !== null && initial.dueKind === "datetime" ? clockOf(due, timeZone) : "";
  const [day, setDay] = useState(initialDay);
  const [clock, setClock] = useState(initialClock);
  const [repeat, setRepeat] = useState<RepeatChoice>(initial.recurrence?.freq ?? "none");

  // A time or a repeat without a day means "starting today".
  const today = () => dayOf(Date.now(), timeZone);
  const pickClock = (value: string) => {
    setClock(value);
    if (value && !day) setDay(today());
  };
  const pickRepeat = (value: RepeatChoice) => {
    setRepeat(value);
    if (value !== "none" && !day) setDay(today());
  };
  const option = (choice: Exclude<RepeatChoice, "none">) => {
    const rule = day ? ruleFor(choice, day, null, initial.recurrence) : null;
    if (rule) return repeatText(rule);
    return { daily: "Every day", weekdays: "Every weekday", weekly: "Every week", monthly: "Every month" }[choice];
  };

  const submit = () => {
    const clean = title.trim();
    if (!clean) return;
    // An untouched due time goes back exactly as it came: a new one would bring its nudge back.
    const kept = day === initialDay && clock === initialClock;
    // Likewise the rule: this occurrence may sit on another day or time than the rule says.
    const sameRepeat = kept && repeat === (initial.recurrence?.freq ?? "none");
    onSubmit({
      title: clean,
      dueAt: kept ? initial.dueAt : day ? new Date(momentOf(day, clock || "00:00", timeZone)).toISOString() : null,
      dueKind: !day ? "none" : clock ? "datetime" : "date",
      // Without a day, a time or repeat still showing means nothing. (Cleared fields are left alone
      // while typing: a date input also reports "" for a half-typed date.)
      recurrence: sameRepeat ? initial.recurrence : day && showRepeat ? ruleFor(repeat, day, clock || null, initial.recurrence) : null,
    });
  };

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
      className="flex flex-col gap-4"
    >
      <div>
        <label htmlFor={`${id}-title`} className="text-[0.9375rem] font-semibold">
          {titleLabel}
        </label>
        <input id={`${id}-title`} value={title} maxLength={200} required onChange={(e) => setTitle(e.target.value)} className={`${field} mt-1.5`} />
      </div>
      <div className="flex flex-wrap gap-3">
        <div className="min-w-0 flex-[1_1_9.75rem]">
          <label htmlFor={`${id}-day`} className="text-[0.9375rem] font-semibold">
            Day
          </label>
          <input id={`${id}-day`} type="date" value={day} onChange={(e) => setDay(e.target.value)} className={`${field} mt-1.5 tabular-nums`} />
        </div>
        <div className="min-w-0 flex-[1_1_9.75rem]">
          <label htmlFor={`${id}-time`} className="text-[0.9375rem] font-semibold">
            Time
          </label>
          <input id={`${id}-time`} type="time" value={clock} onChange={(e) => pickClock(e.target.value)} className={`${field} mt-1.5 tabular-nums`} />
        </div>
      </div>
      <p className="-mt-2 text-[0.875rem] text-fg-muted">
        {!day ? "Without a day, it's for whenever." : clock ? "BudByte nudges you at this time." : "No time set, so it comes up in your morning check-in."}
      </p>
      {showRepeat && (
        <div>
          <label htmlFor={`${id}-repeat`} className="text-[0.9375rem] font-semibold">
            Repeat
          </label>
          <select
            id={`${id}-repeat`}
            value={repeat}
            onChange={(e) => pickRepeat(e.target.value as RepeatChoice)}
            className={`${field} mt-1.5 cursor-pointer`}
          >
            <option value="none">Doesn&apos;t repeat</option>
            {(["daily", "weekdays", "weekly", "monthly"] as const).map((c) => (
              <option key={c} value={c}>
                {option(c)}
              </option>
            ))}
          </select>
        </div>
      )}
      <div className="flex items-center justify-between gap-2 pt-1">
        {onRemove ? (
          <Button type="button" variant="ghost" onClick={onRemove} className="text-danger">
            <Trash2 aria-hidden="true" />
            Remove
          </Button>
        ) : (
          <span />
        )}
        <Button type="submit" disabled={!title.trim()}>
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}
