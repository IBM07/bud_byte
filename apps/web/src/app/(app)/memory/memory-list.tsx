"use client";

import {
  Brain,
  CalendarSync,
  Heart,
  Lightbulb,
  MapPin,
  MessageCircle,
  Monitor,
  Pencil,
  Pin,
  Search,
  Send,
  ShieldAlert,
  Trash2,
  User,
  X,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useDeferredValue, useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/cn";
import { actions } from "@/lib/data/actions";
import type { Channel, Memory, MemoryKind } from "@/lib/data/types";
import { formatRelative } from "@/lib/format";
import { duration, spring } from "@/lib/motion";

type Filter = "all" | "pinned" | MemoryKind | "untrusted";

const FILTERS: { value: Filter; label: string; test: (m: Memory) => boolean }[] = [
  { value: "all", label: "All", test: () => true },
  { value: "pinned", label: "Pinned", test: (m) => m.pinned },
  { value: "person", label: "People", test: (m) => m.kind === "person" },
  { value: "preference", label: "Preferences", test: (m) => m.kind === "preference" },
  { value: "routine", label: "Routines", test: (m) => m.kind === "routine" },
  { value: "place", label: "Places", test: (m) => m.kind === "place" },
  { value: "fact", label: "Facts", test: (m) => m.kind === "fact" },
  { value: "untrusted", label: "Unverified", test: (m) => m.trust === "untrusted" },
];

const KIND: Record<MemoryKind, { label: string; Icon: typeof User }> = {
  person: { label: "Person", Icon: User },
  preference: { label: "Preference", Icon: Heart },
  routine: { label: "Routine", Icon: CalendarSync },
  place: { label: "Place", Icon: MapPin },
  fact: { label: "Fact", Icon: Lightbulb },
};

const SOURCE: Record<Channel, { label: string; Icon: typeof Send }> = {
  telegram: { label: "Telegram", Icon: Send },
  web: { label: "the web app", Icon: MessageCircle },
  desktop: { label: "the desktop app", Icon: Monitor },
};

/** Pinned first, then strongest. */
const byImportance = (a: Memory, b: Memory) => Number(b.pinned) - Number(a.pinned) || b.strength - a.strength;

export function MemoryList({ initial, now }: { initial: Memory[]; now: number }) {
  const [memories, setMemories] = useState(initial);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const deferredQuery = useDeferredValue(query.trim());
  const toast = useToast();
  const searchId = useId();

  const test = FILTERS.find((f) => f.value === filter)!.test;
  const q = deferredQuery.toLowerCase();
  const visible = memories.filter((m) => test(m) && (!q || m.content.toLowerCase().includes(q))).sort(byImportance);

  const fail = (before: Memory[]) => {
    setMemories(before);
    toast({ title: "Couldn't save that change", description: "Check your connection and try again.", tone: "danger" });
  };

  const patch = (id: string, change: Partial<Memory>) =>
    setMemories((list) => list.map((m) => (m.id === id ? { ...m, ...change } : m)));

  const togglePin = async (m: Memory) => {
    const before = memories;
    patch(m.id, { pinned: !m.pinned, strength: m.pinned ? m.strength : Math.max(m.strength, 0.9) });
    const res = await actions.pinMemory(m.id, !m.pinned);
    if (!res.ok) return fail(before);
    toast({ title: m.pinned ? "Unpinned. It can fade again." : "Pinned. This one won't fade." });
  };

  const save = async (m: Memory, content: string) => {
    const before = memories;
    patch(m.id, { content });
    const res = await actions.editMemory(m.id, content);
    if (!res.ok) return fail(before);
    toast({
      title: "Memory updated",
      description: "BudByte learns from your corrections.",
      action: { label: "Undo", onClick: () => patch(m.id, { content: m.content }) },
    });
  };

  const forget = async (m: Memory) => {
    const before = memories;
    const index = memories.findIndex((x) => x.id === m.id);
    setMemories((list) => list.filter((x) => x.id !== m.id));
    const res = await actions.forgetMemory(m.id);
    if (!res.ok) return fail(before);
    toast({
      title: "Forgotten",
      description: m.content,
      action: {
        label: "Undo",
        onClick: () =>
          setMemories((list) => (list.some((x) => x.id === m.id) ? list : [...list.slice(0, index), m, ...list.slice(index)])),
      },
    });
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="relative">
        <label htmlFor={searchId} className="sr-only">
          Search memories
        </label>
        <Search className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-fg-muted" aria-hidden="true" />
        <input
          id={searchId}
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search memories"
          autoComplete="off"
          className="min-h-12 w-full rounded-md border border-border bg-surface pl-12 pr-12 shadow-sm outline-none transition-[border-color,box-shadow] duration-(--duration-fast) placeholder:text-fg-muted focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-primary/25 [&::-webkit-search-cancel-button]:hidden"
        />
        {query && (
          <button
            type="button"
            onClick={() => setQuery("")}
            aria-label="Clear search"
            className="absolute right-1 top-1/2 grid size-10 -translate-y-1/2 cursor-pointer place-items-center rounded-md text-fg-muted hover:bg-surface-2 hover:text-fg"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        )}
      </div>

      <div
        role="radiogroup"
        aria-label="Filter memories"
        className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0 sm:pb-0"
      >
        {FILTERS.map((f) => {
          const count = memories.filter(f.test).length;
          if (count === 0 && f.value !== "all" && f.value !== filter) return null;
          const active = filter === f.value;
          return (
            <button
              key={f.value}
              type="button"
              role="radio"
              aria-checked={active}
              onClick={() => setFilter(f.value)}
              className={cn(
                "relative inline-flex min-h-10 shrink-0 cursor-pointer items-center gap-1.5 rounded-full border px-3.5 text-[0.9375rem] font-medium transition-colors duration-(--duration-fast)",
                active ? "border-primary text-on-primary" : "border-border bg-surface text-fg-muted hover:text-fg",
              )}
            >
              {active && (
                <motion.span layoutId="memory-filter-pill" className="absolute inset-0 rounded-full bg-primary" transition={spring.snappy} />
              )}
              <span className="relative">{f.label}</span>
              <span className={cn("relative tabular-nums", active ? "opacity-80" : "opacity-70")}>{count}</span>
            </button>
          );
        })}
      </div>

      <p className="text-[0.9375rem] text-fg-muted" aria-live="polite">
        {visible.length === 1 ? "1 memory" : `${visible.length} memories`}
        {deferredQuery && ` matching "${deferredQuery}"`}
      </p>

      {visible.length === 0 ? (
        <EmptyState
          icon={Brain}
          title={deferredQuery ? `Nothing matches "${deferredQuery}"` : "No memories here yet"}
          action={
            deferredQuery || filter !== "all" ? (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setQuery("");
                  setFilter("all");
                }}
              >
                Show all memories
              </Button>
            ) : undefined
          }
        >
          {deferredQuery
            ? "Try a different word, or ask BudByte in Chat. It searches by meaning, not just exact words."
            : "Tell BudByte something in Chat or on Telegram and it shows up here."}
        </EmptyState>
      ) : (
        <ul className="flex flex-col gap-3">
          <AnimatePresence initial={false} mode="popLayout">
            {visible.map((m) => (
              <motion.li
                key={m.id}
                layout
                initial={{ opacity: 0, scale: 0.98 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.96, transition: { duration: duration.fast } }}
                transition={spring.gentle}
              >
                <MemoryCard
                  memory={m}
                  query={deferredQuery}
                  now={now}
                  onTogglePin={togglePin}
                  onSave={save}
                  onForget={forget}
                />
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      )}
    </div>
  );
}

function strengthLabel(s: number) {
  if (s >= 0.75) return "Strong";
  if (s >= 0.45) return "Steady";
  return "Fading";
}

function MemoryCard({
  memory: m,
  query,
  now,
  onTogglePin,
  onSave,
  onForget,
}: {
  memory: Memory;
  query: string;
  now: number;
  onTogglePin: (m: Memory) => void;
  onSave: (m: Memory, content: string) => void;
  onForget: (m: Memory) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(m.content);
  const editId = useId();
  const { label: kindLabel, Icon: KindIcon } = KIND[m.kind];
  const source = SOURCE[m.source];
  const strength = strengthLabel(m.strength);
  // Strength as opacity, floored at 0.6 so the faintest text still passes 4.5:1.
  const opacity = 0.6 + 0.4 * m.strength;
  const bars = Math.max(1, Math.round(m.strength * 5));

  const submit = () => {
    const next = draft.trim();
    setEditing(false);
    if (next && next !== m.content) onSave(m, next);
    else setDraft(m.content);
  };

  return (
    <article
      aria-label={m.content}
      className={cn(
        "rounded-lg border bg-surface p-4 shadow-sm sm:p-5",
        m.pinned ? "border-primary/40" : "border-border",
      )}
    >
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:gap-3">
        <div className="min-w-0 flex-1">
          {editing ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                submit();
              }}
              className="flex flex-col gap-2"
            >
              <label htmlFor={editId} className="sr-only">
                Edit memory
              </label>
              <textarea
                id={editId}
                value={draft}
                autoFocus
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    submit();
                  }
                  if (e.key === "Escape") {
                    setDraft(m.content);
                    setEditing(false);
                  }
                }}
                className="min-h-20 w-full resize-none rounded-md border border-primary bg-surface px-3 py-2 outline-none ring-2 ring-primary/25 [field-sizing:content]"
              />
              <div className="flex gap-2">
                <Button type="submit" size="sm">
                  Save
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setDraft(m.content);
                    setEditing(false);
                  }}
                >
                  Cancel
                </Button>
              </div>
            </form>
          ) : (
            <p
              className="text-[1.0625rem] font-medium leading-snug transition-opacity duration-(--duration-slow)"
              style={{ opacity }}
            >
              <Marked text={m.content} query={query} />
            </p>
          )}

          <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[0.875rem] text-fg-muted">
            <span className="inline-flex items-center gap-1">
              <KindIcon className="size-3.5" aria-hidden="true" />
              {kindLabel}
            </span>
            <span className="inline-flex items-center gap-1.5" title={`Strength ${Math.round(m.strength * 100)}%`}>
              <span className="flex items-end gap-0.5" aria-hidden="true">
                {Array.from({ length: 5 }, (_, i) => (
                  <span
                    key={i}
                    className={cn("w-1 rounded-full", i < bars ? "bg-primary" : "bg-border")}
                    style={{ height: 6 + i * 2 }}
                  />
                ))}
              </span>
              {m.pinned ? "Pinned" : strength}
            </span>
            <span className="inline-flex items-center gap-1">
              <source.Icon className="size-3.5" aria-hidden="true" />
              Learned {formatRelative(m.createdAt, now)} from {source.label}
            </span>
            {m.lastRecalledAt && <span>Last used {formatRelative(m.lastRecalledAt, now)}</span>}
          </div>

          {m.trust === "untrusted" && (
            <Chip tone="warning" className="mt-2.5">
              <ShieldAlert aria-hidden="true" />
              Unverified: from forwarded content. Never used to approve actions.
            </Chip>
          )}
        </div>

        {!editing && (
          <div className="-mb-2 -mr-2 flex shrink-0 items-center self-end sm:-mb-0 sm:-mt-2 sm:self-start">
            <Button
              variant="ghost"
              size="icon"
              aria-pressed={m.pinned}
              aria-label={m.pinned ? "Unpin memory" : "Pin memory"}
              title={m.pinned ? "Unpin" : "Pin so it never fades"}
              onClick={() => onTogglePin(m)}
              className={cn(m.pinned ? "text-primary" : "text-fg-muted")}
            >
              <Pin aria-hidden="true" className={cn(m.pinned && "fill-current")} />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Edit memory"
              title="Edit"
              onClick={() => setEditing(true)}
              className="text-fg-muted"
            >
              <Pencil aria-hidden="true" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Forget memory"
              title="Forget"
              onClick={() => onForget(m)}
              className="text-fg-muted hover:text-danger"
            >
              <Trash2 aria-hidden="true" />
            </Button>
          </div>
        )}
      </div>
    </article>
  );
}

/** Marks search matches with the highlighter (no swipe: lists re-render as you type). */
function Marked({ text, query }: { text: string; query: string }) {
  if (!query) return text;
  const escaped = query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const parts = text.split(new RegExp(`(${escaped})`, "gi"));
  return parts.map((part, i) =>
    i % 2 === 1 ? (
      <mark key={i} className="highlight">
        {part}
      </mark>
    ) : (
      part
    ),
  );
}
