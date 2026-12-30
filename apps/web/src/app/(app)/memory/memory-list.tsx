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
import { useDeferredValue, useEffect, useEffectEvent, useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { FilterPills } from "@/components/ui/filter-pills";
import { Chip } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/cn";
import { actions, type Result } from "@/lib/data/actions";
import type { Channel, Memory, MemoryKind } from "@/lib/data/types";
import { formatRelative } from "@/lib/format";
import { mergeFresh, trackSaves } from "@/lib/fresh-list";
import { duration, spring } from "@/lib/motion";
import { useFresh } from "@/lib/use-fresh";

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

const SEARCH_MIN = 3;
const SEARCH_DEBOUNCE_MS = 300;

/** Pinned first, then strongest. */
const byImportance = (a: Memory, b: Memory) => Number(b.pinned) - Number(a.pinned) || b.strength - a.strength;

export function MemoryList({ initial, now }: { initial: Memory[]; now: number }) {
  const [memories, setMemories] = useState(initial);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const deferredQuery = useDeferredValue(query.trim());
  const toast = useToast();
  const searchId = useId();
  // The meaning-search answer for one term. It only counts while that is still the term typed, so a
  // dropped request can never leave the screen waiting: `searching` is derived, not stored.
  const [found, setFound] = useState<{ term: string; items: Memory[] } | null>(null);
  // Forgotten here. They stay in the lists and are only not drawn, so a late list or search answer
  // can't show one again, and Undo or a failed delete puts it back where it was.
  const [forgotten, setForgotten] = useState<ReadonlySet<string>>(new Set());
  // The ones whose DELETE is held back while Undo is on screen.
  const pending = useRef(new Map<string, { dismiss: () => void }>());
  const saves = useRef(trackSaves());
  const editing = useRef(new Set<string>());

  useFresh(initial, (fresh) =>
    setMemories((shown) => mergeFresh(fresh, shown, (id) => saves.current.has(id), (id) => editing.current.has(id))),
  );

  // Meaning search: from 3 characters, 300 ms after the last keystroke; a newer query aborts the older one.
  const term = query.trim();
  const searchable = term.length >= SEARCH_MIN;
  const searching = searchable && found?.term !== term;
  useEffect(() => {
    if (!searchable) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      const res = await actions.searchMemories(term, controller.signal);
      if (controller.signal.aborted) return;
      // A failed search just means no extra group: the instant filter still works.
      setFound({ term, items: res.ok ? res.memories : [] });
    }, SEARCH_DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [term, searchable]);

  const test = FILTERS.find((f) => f.value === filter)!.test;
  const q = deferredQuery.toLowerCase();
  const kept = memories.filter((m) => !forgotten.has(m.id));
  const visible = kept.filter((m) => test(m) && (!q || m.content.toLowerCase().includes(q))).sort(byImportance);
  // Closest matches: what the server found that the instant filter hasn't already shown. Rows come
  // from the response, so a memory past the loaded list still appears.
  const shown = new Set(visible.map((m) => m.id));
  const closest = searchable && found?.term === term ? found.items.filter((m) => !shown.has(m.id) && !forgotten.has(m.id) && test(m)) : [];

  const failToast = (error: string) => toast({ title: "Couldn't save that change", description: error, tone: "danger" });

  // Every change touches both lists, and only the affected row, so a rollback never undoes anything else.
  const patch = (id: string, change: Partial<Memory>) => {
    const apply = (list: Memory[]) => list.map((m) => (m.id === id ? { ...m, ...change } : m));
    setMemories(apply);
    setFound((f) => (f ? { ...f, items: apply(f.items) } : f));
  };
  const hide = (id: string, hidden: boolean) =>
    setForgotten((set) => {
      const next = new Set(set);
      if (hidden) next.add(id);
      else next.delete(id);
      return next;
    });

  /** Send a change; until it is answered (and a moment longer) a fresh list can't undo it. */
  const change = async (id: string, send: () => Promise<Result>) => {
    saves.current.start(id);
    try {
      return await send();
    } finally {
      saves.current.end(id);
    }
  };

  const setEditing = (id: string, open: boolean) => void (open ? editing.current.add(id) : editing.current.delete(id));

  const togglePin = async (m: Memory) => {
    patch(m.id, { pinned: !m.pinned, strength: m.pinned ? m.strength : Math.max(m.strength, 0.9) });
    const res = await change(m.id, () => actions.pinMemory(m.id, !m.pinned));
    if (!res.ok) {
      patch(m.id, { pinned: m.pinned, strength: m.strength });
      return failToast(res.error);
    }
    toast({ title: m.pinned ? "Unpinned. It can fade again." : "Pinned. This one won't fade." });
  };

  const save = async (m: Memory, content: string) => {
    patch(m.id, { content });
    const res = await change(m.id, () => actions.editMemory(m.id, content));
    if (!res.ok) {
      patch(m.id, { content: m.content });
      return failToast(res.error);
    }
    toast({
      title: "Memory updated",
      description: "BudByte learns from your corrections.",
      action: {
        label: "Undo",
        onClick: async () => {
          patch(m.id, { content: m.content });
          const undone = await change(m.id, () => actions.editMemory(m.id, m.content));
          if (!undone.ok) {
            patch(m.id, { content });
            failToast(undone.error);
          }
        },
      },
    });
  };

  /** Send a held-back delete. If the server refuses, the card comes back with the reason. */
  const flush = async (id: string, keepalive = false) => {
    const held = pending.current.get(id);
    if (!held) return;
    pending.current.delete(id);
    // Whatever sends the delete ends the Undo window, so a visible Undo always still works.
    held.dismiss();
    const res = await actions.forgetMemory(id, { keepalive });
    if (res.ok) return;
    hide(id, false);
    failToast(res.error);
  };

  // Leaving the page (closing the tab, going to another screen) must not lose a forget.
  const flushAll = useEffectEvent(() => {
    for (const id of [...pending.current.keys()]) void flush(id, true);
  });
  useEffect(() => {
    const onHide = () => document.visibilityState === "hidden" && flushAll();
    window.addEventListener("pagehide", flushAll);
    document.addEventListener("visibilitychange", onHide);
    return () => {
      window.removeEventListener("pagehide", flushAll);
      document.removeEventListener("visibilitychange", onHide);
      flushAll();
    };
  }, []);

  /** Hides the card now; the real delete waits until the Undo toast closes. Undo sends nothing. */
  const forget = (m: Memory) => {
    hide(m.id, true);
    const entry = { dismiss: () => {} };
    pending.current.set(m.id, entry);
    const handle = toast({
      title: "Forgotten",
      description: m.content,
      action: {
        label: "Undo",
        onClick: () => {
          if (pending.current.delete(m.id)) hide(m.id, false);
        },
      },
      onClose: () => void flush(m.id),
    });
    entry.dismiss = handle.dismiss;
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

      <FilterPills
        label="Filter memories"
        layoutId="memory-filter-pill"
        value={filter}
        onChange={setFilter}
        options={FILTERS.map((f) => ({ value: f.value, label: f.label, count: kept.filter(f.test).length })).filter(
          (o) => o.count > 0 || o.value === "all" || o.value === filter,
        )}
      />

      <p className="text-[0.9375rem] text-fg-muted" aria-live="polite">
        {visible.length === 1 ? "1 memory" : `${visible.length} memories`}
        {deferredQuery && ` matching "${deferredQuery}"`}
      </p>

      {kept.length === 0 ? (
        <EmptyState icon={Brain} title="No memories yet">
          Tell BudByte something to remember, on Telegram or in Chat.
        </EmptyState>
      ) : visible.length === 0 && closest.length === 0 && !searching ? (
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
            : "Nothing in this group yet."}
        </EmptyState>
      ) : (
        <>
          <CardList
            memories={visible}
            query={deferredQuery}
            now={now}
            onTogglePin={togglePin}
            onSave={save}
            onForget={forget}
            onEditing={setEditing}
          />
          {searchable && (closest.length > 0 || searching) && (
            <section aria-labelledby={`${searchId}-closest`} className="flex flex-col gap-3">
              <h2 id={`${searchId}-closest`} className="text-[1.0625rem] font-bold">
                Closest matches
              </h2>
              {closest.length > 0 ? (
                <CardList
                  memories={closest}
                  query=""
                  now={now}
                  onTogglePin={togglePin}
                  onSave={save}
                  onForget={forget}
                  onEditing={setEditing}
                />
              ) : (
                <p className="text-[0.9375rem] text-fg-muted" role="status">
                  Searching by meaning…
                </p>
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}

function CardList({
  memories,
  query,
  now,
  onTogglePin,
  onSave,
  onForget,
  onEditing,
}: {
  memories: Memory[];
  query: string;
  now: number;
  onTogglePin: (m: Memory) => void;
  onSave: (m: Memory, content: string) => void;
  onForget: (m: Memory) => void;
  onEditing: (id: string, open: boolean) => void;
}) {
  return (
    <ul className="flex flex-col gap-3">
      <AnimatePresence initial={false} mode="popLayout">
        {memories.map((m) => (
          <motion.li
            key={m.id}
            layout
            initial={{ opacity: 0, scale: 0.98 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.96, transition: { duration: duration.fast } }}
            transition={spring.gentle}
          >
            <MemoryCard memory={m} query={query} now={now} onTogglePin={onTogglePin} onSave={onSave} onForget={onForget} onEditing={onEditing} />
          </motion.li>
        ))}
      </AnimatePresence>
    </ul>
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
  onEditing,
}: {
  memory: Memory;
  query: string;
  now: number;
  onTogglePin: (m: Memory) => void;
  onSave: (m: Memory, content: string) => void;
  onForget: (m: Memory) => void;
  onEditing: (id: string, open: boolean) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(m.content);
  const editId = useId();
  // A fresh list must not take away the card someone is typing in.
  const report = useEffectEvent(onEditing);
  useEffect(() => {
    if (!editing) return;
    const id = m.id;
    report(id, true);
    return () => report(id, false);
  }, [editing, m.id]);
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
              onClick={() => {
                setDraft(m.content); // it may have changed since this card was first drawn
                setEditing(true);
              }}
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
