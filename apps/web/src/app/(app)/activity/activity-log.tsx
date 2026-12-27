"use client";

import { Bell, Brain, Check, History, Inbox, MessageCircle, MousePointerClick, TimerOff, X, type LucideIcon } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import { FilterPills } from "@/components/ui/filter-pills";
import { Chip } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { TierBadge } from "@/components/ui/tier-badge";
import type { ActivityEntry, ActivityKind, Channel } from "@/lib/data/types";
import { formatDay, formatTime } from "@/lib/format";
import { duration, spring } from "@/lib/motion";

type Filter = "all" | ActivityKind;

const KIND: Record<ActivityKind, { label: string; plural: string; Icon: LucideIcon }> = {
  action: { label: "Action", plural: "Actions", Icon: MousePointerClick },
  approval: { label: "Approval", plural: "Approvals", Icon: Inbox },
  nudge: { label: "Nudge", plural: "Nudges", Icon: Bell },
  memory: { label: "Memory", plural: "Memories", Icon: Brain },
  chat: { label: "Chat", plural: "Chat", Icon: MessageCircle },
};

const CHANNEL: Record<Channel, string> = { telegram: "Telegram", web: "web app", desktop: "desktop app" };

const OUTCOME: Record<NonNullable<ActivityEntry["outcome"]>, { label: string; tone: "success" | "neutral" | "warning"; Icon: LucideIcon }> = {
  done: { label: "Done", tone: "success", Icon: Check },
  denied: { label: "Denied", tone: "neutral", Icon: X },
  expired: { label: "Expired", tone: "neutral", Icon: TimerOff },
  snoozed: { label: "Snoozed", tone: "warning", Icon: Bell },
  ignored: { label: "Ignored", tone: "neutral", Icon: X },
};

/** Day key in the user's zone, so "Today" means their today. */
const dayKey = (iso: string, timeZone: string) => new Intl.DateTimeFormat("en-CA", { timeZone }).format(new Date(iso));

export function ActivityLog({
  entries,
  timeZone,
  now,
  truncated,
}: {
  entries: ActivityEntry[];
  timeZone: string;
  now: number;
  truncated: boolean;
}) {
  const [filter, setFilter] = useState<Filter>("all");

  const kinds = (Object.keys(KIND) as ActivityKind[]).filter((k) => entries.some((e) => e.kind === k));
  const visible = entries.filter((e) => filter === "all" || e.kind === filter);

  // Entries arrive newest first; group consecutive ones by day.
  const days: { key: string; label: string; items: ActivityEntry[] }[] = [];
  for (const e of visible) {
    const key = dayKey(e.at, timeZone);
    const last = days.at(-1);
    if (last?.key === key) last.items.push(e);
    else days.push({ key, label: formatDay(e.at, timeZone, now), items: [e] });
  }

  return (
    <div className="flex flex-col gap-6">
      {kinds.length > 1 && (
        <FilterPills
          label="Filter activity"
          layoutId="activity-filter-pill"
          value={filter}
          onChange={setFilter}
          options={[
            { value: "all", label: "All", count: entries.length },
            ...kinds.map((k) => ({ value: k, label: KIND[k].plural, count: entries.filter((e) => e.kind === k).length })),
          ]}
        />
      )}

      {visible.length === 0 ? (
        <EmptyState icon={History} title="Nothing logged yet">
          Once BudByte nudges you about a to-do, it shows up here.
        </EmptyState>
      ) : (
        <AnimatePresence initial={false} mode="popLayout">
          {days.map((day) => (
            <motion.section
              key={day.key}
              layout
              aria-labelledby={`day-${day.key}`}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0, transition: { duration: duration.fast } }}
              transition={spring.gentle}
            >
              <h2 id={`day-${day.key}`} className="mb-2 text-[1.1875rem] font-bold">
                {day.label}
              </h2>
              <ol className="relative">
                <AnimatePresence initial={false} mode="popLayout">
                  {day.items.map((e, i) => (
                    <motion.li
                      key={e.id}
                      layout
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, transition: { duration: duration.fast } }}
                      transition={spring.gentle}
                      className="relative"
                    >
                      <Entry entry={e} timeZone={timeZone} last={i === day.items.length - 1} />
                    </motion.li>
                  ))}
                </AnimatePresence>
              </ol>
            </motion.section>
          ))}
        </AnimatePresence>
      )}
      {truncated && <p className="text-[0.9375rem] text-fg-muted">Showing the latest {entries.length}.</p>}
    </div>
  );
}

function Entry({ entry: e, timeZone, last }: { entry: ActivityEntry; timeZone: string; last: boolean }) {
  const { label, Icon } = KIND[e.kind];
  const outcome = e.outcome ? OUTCOME[e.outcome] : null;
  const waiting = e.kind === "approval" && !e.outcome;

  return (
    <article className="grid grid-cols-[4.5rem_2.5rem_1fr] gap-x-2 sm:grid-cols-[5.5rem_2.5rem_1fr] sm:gap-x-3">
      <time dateTime={e.at} className="pt-2 text-right text-[0.875rem] tabular-nums text-fg-muted">
        {formatTime(e.at, timeZone)}
      </time>
      <div className="relative flex justify-center" aria-hidden="true">
        {/* Timeline rail between entries. */}
        {!last && <span className="absolute bottom-0 top-10 w-px bg-border" />}
        <span className="relative mt-0.5 grid size-9 place-items-center rounded-full border border-border bg-surface text-fg-muted">
          <Icon className="size-4" />
        </span>
      </div>
      <div className="min-w-0 pb-5 pt-1.5">
        <h3 className="font-sans font-semibold leading-snug tracking-normal [font-variation-settings:normal] [overflow-wrap:anywhere]">
          <span className="sr-only">{label}: </span>
          {e.title}
        </h3>
        {e.detail && <p className="mt-0.5 text-[0.9375rem] text-fg-muted">{e.detail}</p>}
        <div className="mt-2 flex flex-wrap items-center gap-2 text-[0.875rem] text-fg-muted">
          {e.tier !== undefined && <TierBadge tier={e.tier} />}
          {outcome && (
            <Chip tone={outcome.tone}>
              <outcome.Icon aria-hidden="true" />
              {outcome.label}
            </Chip>
          )}
          {waiting && <Chip tone="warning">Waiting for you</Chip>}
          <span>via {CHANNEL[e.channel]}</span>
        </div>
      </div>
    </article>
  );
}
