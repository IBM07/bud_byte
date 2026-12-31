"use client";

import { ArrowRight, ArrowUp, Check, Clock, ListChecks, Pencil, Trash2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Popover } from "radix-ui";
import { Fragment, useEffect, useRef, useState } from "react";

import { LogoMark } from "@/components/shell/logo";
import { type TodoEdit, TodoForm } from "@/components/todos/todo-form";
import { Button } from "@/components/ui/button";
import { Highlight } from "@/components/ui/highlight";
import { LlmTierBadge } from "@/components/ui/llm-tier-badge";
import { useToast } from "@/components/ui/toast";
import { mergeHistory, useChatRefresh } from "@/lib/chat-refresh";
import { cn } from "@/lib/cn";
import { CHAT_ERROR_COPY, type ChatErrorCode, findDelivered, streamChat } from "@/lib/chat-stream";
import { actions as api } from "@/lib/data/actions";
import type { ChatAction, ChatChip, ChatMessage, LlmTier } from "@/lib/data/types";
import { formatDay, formatTime } from "@/lib/format";
import { LLM_TIERS } from "@/lib/llm-tier";
import { duration, spring } from "@/lib/motion";
import { withoutBold } from "@/lib/plain-text";
import { dueText, type Editable } from "@/lib/todos";

const SUGGESTIONS = ["Remind me to call the dentist", "Where was I?", "Sam prefers tea after 4 pm"];
const CHANNEL_LABEL = { telegram: "via Telegram", web: "", desktop: "via the desktop app" } as const;

export function ChatThread({
  initial,
  initialTier,
  timeZone,
  now,
}: {
  initial: ChatMessage[];
  initialTier: LlmTier;
  timeZone: string;
  now: number;
}) {
  const router = useRouter();
  const [messages, setMessages] = useState(initial);
  const [tier, setTier] = useState(initialTier);
  const abortRef = useRef<AbortController | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [savingChips, setSavingChips] = useState(0);
  const [freshIds, setFreshIds] = useState<Set<string>>(new Set());
  const rootRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const toast = useToast();
  // Follow new messages only while the reader is at the bottom (or sending), so someone reading
  // older messages isn't pulled down when a Telegram turn arrives.
  const atBottomRef = useRef(true);
  const sendingRef = useRef(false);

  // Turns sent on Telegram (or in another tab) show up here without a reload.
  const nudgeRefresh = useChatRefresh({
    enabled: !busy && savingChips === 0,
    onHistory: (history) => {
      setMessages((m) => mergeHistory(m, history.messages, Date.now()));
      setTier(history.tier);
    },
    onUnauthorized: () => router.replace("/sign-in?expired=1"),
  });

  // Stop reading the stream when the user leaves the screen.
  useEffect(() => () => abortRef.current?.abort(), []);

  useEffect(() => {
    // Scrolling up means "I'm reading back"; reaching the end again means "follow". Our own scroll
    // to the end only ever moves down, so it never counts as leaving.
    let lastY = window.scrollY;
    const measure = () => {
      const below = document.documentElement.scrollHeight - window.innerHeight - window.scrollY;
      if (below <= 120) atBottomRef.current = true;
      else if (window.scrollY < lastY) atBottomRef.current = false;
      lastY = window.scrollY;
    };
    window.addEventListener("scroll", measure, { passive: true });
    return () => window.removeEventListener("scroll", measure);
  }, []);

  // To the real end of the page: only there does the sticky typing box cover no message.
  const follow = () => {
    if (!atBottomRef.current && !sendingRef.current) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    atBottomRef.current = true;
    window.scrollTo({ top: document.documentElement.scrollHeight, behavior: reduce ? "instant" : "smooth" });
  };

  useEffect(follow, [messages]);

  // The typing box growing, the suggestions coming back or a card changing height also move the end.
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const observer = new ResizeObserver(follow);
    observer.observe(root);
    return () => observer.disconnect();
  }, []);

  const recover = async (code: ChatErrorCode, body: string, sentId: string, started: boolean, shown: ReadonlySet<string>) => {
    // A failure before the reply started says nothing about whether the server saved the message
    // (a dropped connection, or an error after the save): ask it, so we never invite a duplicate.
    const delivered = started ? null : await findDelivered(body, shown);
    if (delivered === "unauthorized") {
      router.replace("/sign-in?expired=1");
      return;
    }
    if (delivered) {
      setMessages((m) => mergeHistory(m, delivered, Date.now()));
      toast(
        code === "network"
          ? { title: "Connection dropped", description: "BudByte got your message. The reply will show up here in a moment." }
          : { title: "No reply this time", description: CHAT_ERROR_COPY[code], tone: "danger" },
      );
      return;
    }
    // Cut off mid-reply: the server keeps going and saves the whole reply, which the refresh picks up.
    if (started && code === "network") {
      toast({ title: "Connection dropped", description: "The rest of the reply will show up here in a moment." });
      return;
    }
    // Nothing streamed yet: roll the optimistic message back and give the text back to the user.
    if (!started) {
      setMessages((m) => m.filter((x) => x.id !== sentId));
      setDraft(body);
    }
    toast({
      title: code === "quota" ? "Daily allowance used" : "Message not sent",
      description: CHAT_ERROR_COPY[code],
      tone: "danger",
    });
  };

  const send = async (text: string) => {
    const body = text.trim();
    if (!body || busy) return;
    setDraft("");
    setBusy(true);
    sendingRef.current = true;
    const shown = new Set(messages.map((m) => m.id)); // everything on screen before this send
    const stamp = Date.now();
    const userMsg: ChatMessage = { id: `u-${stamp}`, role: "user", text: body, at: new Date().toISOString(), channel: "web" };
    const replyId = `b-${stamp}`;
    // Optimistic: the message is on screen before the server hears about it.
    setMessages((m) => [...m, userMsg]);

    const controller = new AbortController();
    abortRef.current = controller;
    let started = false;
    let failed = false;
    let failure: ChatErrorCode | null = null;

    await streamChat(
      body,
      {
        onToken: (delta) => {
          if (!started) {
            started = true;
            setMessages((m) => [...m, { id: replyId, role: "buddy", text: delta, at: new Date().toISOString(), channel: "web" }]);
          } else {
            setMessages((m) => m.map((x) => (x.id === replyId ? { ...x, text: x.text + delta } : x)));
          }
        },
        onDone: (d) => {
          setTier(d.tier);
          if (started) {
            setMessages((m) => m.map((x) => (x.id === replyId ? { ...x, chips: d.chips, ...(d.actions.length > 0 ? { actions: d.actions } : {}), ...(d.links.length > 0 ? { links: d.links } : {}) } : x)));
            setFreshIds((f) => new Set(f).add(replyId));
          }
        },
        onError: (code) => {
          failed = true;
          if (code === "unauthorized") {
            router.replace("/sign-in?expired=1");
            return;
          }
          failure = code;
        },
      },
      controller.signal,
    );

    sendingRef.current = false;
    if (controller.signal.aborted) return; // unmounted: leave state alone
    if (failure) await recover(failure, body, userMsg.id, started, shown);
    if (!failed) inputRef.current?.focus();
    setBusy(false);
    nudgeRefresh(); // a conversation is going on: check back soon
  };

  const changeChip = async (messageId: string, chip: ChatChip, next: ChatChip | null, save: () => Promise<{ ok: boolean }>) => {
    const show = (from: ChatChip | null, to: ChatChip | null) =>
      setMessages((m) =>
        m.map((x) => {
          if (x.id !== messageId) return x;
          const others = (x.chips ?? []).filter((c) => c.id !== chip.id);
          const at = (x.chips ?? []).findIndex((c) => c.id === from?.id);
          return { ...x, chips: to ? others.toSpliced(at < 0 ? others.length : at, 0, to) : others };
        }),
      );
    // A refresh meanwhile would bring the old chip back.
    setSavingChips((n) => n + 1);
    show(chip, next);
    const res = await save();
    if (!res.ok) show(next, chip);
    setSavingChips((n) => n - 1);
  };

  const waiting = busy && messages.at(-1)?.role === "user";

  return (
    <div ref={rootRef} className="flex flex-col">
      <div role="log" aria-live="polite" aria-label="Conversation" className="flex flex-col gap-5 pb-6">
        {messages.length === 0 && (
          <p className="rounded-lg border border-dashed border-border p-6 text-fg-muted">
            Nothing here yet. Tell BudByte something you want to remember, or something you need to do.
          </p>
        )}
        {messages.map((msg, i) => {
          const showDay = i === 0 || formatDay(messages[i - 1].at, timeZone, now) !== formatDay(msg.at, timeZone, now);
          return (
            <Fragment key={msg.id}>
              {showDay && (
                <div className="my-2 flex items-center gap-3 text-[0.8125rem] text-fg-muted" role="separator">
                  <span className="h-px flex-1 bg-border" />
                  {formatDay(msg.at, timeZone, now)}
                  <span className="h-px flex-1 bg-border" />
                </div>
              )}
              <Message
                msg={msg}
                timeZone={timeZone}
                now={now}
                fresh={freshIds.has(msg.id)}
                onChipChange={(chip, next, save) => void changeChip(msg.id, chip, next, save)}
              />
            </Fragment>
          );
        })}
        <AnimatePresence>
          {waiting && (
            <motion.div
              key="typing"
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, transition: { duration: duration.fast } }}
              className="flex items-center gap-3"
            >
              <LogoMark className="size-7" />
              <span className="flex gap-1" aria-label="BudByte is typing">
                {[0, 1, 2].map((d) => (
                  <span
                    key={d}
                    className="size-2 rounded-full bg-fg-muted motion-safe:animate-bounce"
                    style={{ animationDelay: `${d * 120}ms` }}
                  />
                ))}
              </span>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void send(draft);
        }}
        className="sticky bottom-[calc(4rem+env(safe-area-inset-bottom))] z-10 -mx-1 flex flex-col gap-2 bg-bg px-1 pb-3 pt-2 md:bottom-0 md:pb-6"
      >
        {tier !== "full" && (
          <p role="status" className="flex flex-wrap items-center gap-x-2 gap-y-1 px-1 text-[0.875rem] text-fg-muted">
            <LlmTierBadge tier={tier} />
            <span>{LLM_TIERS[tier].meaning}</span>
          </p>
        )}
        {draft === "" && !busy && (
          <div className="scroll-fade-x flex gap-2 overflow-x-auto pb-1 [scrollbar-width:none]" aria-label="Suggestions">
            {SUGGESTIONS.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => {
                  setDraft(s);
                  inputRef.current?.focus();
                }}
                className="min-h-9 shrink-0 cursor-pointer rounded-full border border-border bg-surface px-3 text-[0.875rem] text-fg-muted transition-colors duration-(--duration-fast) hover:border-primary hover:text-fg"
              >
                {s}
              </button>
            ))}
          </div>
        )}
        <div className="flex items-end gap-2 rounded-lg border border-border bg-surface p-2 shadow-sm focus-within:border-primary">
          <label htmlFor="chat-input" className="sr-only">
            Message BudByte
          </label>
          <textarea
            id="chat-input"
            ref={inputRef}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void send(draft);
              }
            }}
            rows={1}
            placeholder="Tell BudByte anything…"
            className="max-h-40 min-h-11 flex-1 resize-none bg-transparent px-2 py-2.5 outline-none [field-sizing:content] placeholder:text-fg-muted focus-visible:outline-none"
          />
          <Button type="submit" size="icon" aria-label="Send" disabled={!draft.trim() || busy} className="rounded-md">
            <ArrowUp aria-hidden="true" />
          </Button>
        </div>
        <p className="hidden px-1 text-[0.8125rem] text-fg-muted md:block">Enter to send, Shift + Enter for a new line.</p>
      </form>
    </div>
  );
}

function Message({
  msg,
  timeZone,
  now,
  fresh,
  onChipChange,
}: {
  msg: ChatMessage;
  timeZone: string;
  now: number;
  fresh: boolean;
  onChipChange: (chip: ChatChip, next: ChatChip | null, save: () => Promise<{ ok: boolean }>) => void;
}) {
  const meta = [formatTime(msg.at, timeZone), CHANNEL_LABEL[msg.channel]].filter(Boolean).join(", ");

  if (msg.role === "user") {
    return (
      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={spring.gentle}
        className="ml-auto flex max-w-[85%] flex-col items-end gap-1"
      >
        <p className="rounded-lg rounded-br-sm bg-primary-soft px-4 py-2.5 text-fg">{msg.text}</p>
        <span className="text-[0.75rem] text-fg-muted">{meta}</span>
      </motion.div>
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={spring.gentle}
      className="flex max-w-[92%] gap-3"
    >
      <LogoMark className="mt-0.5 size-7 shrink-0" />
      <div className="flex min-w-0 flex-col gap-2">
        <span className="sr-only">BudByte:</span>
        <p className="whitespace-pre-line text-[1.0625rem]">{withoutBold(msg.text)}</p>
        {msg.chips && msg.chips.length > 0 && (
          <ul className="flex flex-wrap gap-2" aria-label="To-dos BudByte added">
            {msg.chips.map((chip, i) => (
              <li key={chip.id} className="min-w-0 max-w-full">
                <CapturedChip
                  chip={chip}
                  timeZone={timeZone}
                  now={now}
                  fresh={fresh}
                  delay={i * 0.12}
                  onChange={(next, save) => onChipChange(chip, next, save)}
                />
              </li>
            ))}
          </ul>
        )}
        {msg.actions && msg.actions.length > 0 && (
          <ul className="flex flex-col gap-2" aria-label="Actions for what BudByte saved">
            {msg.actions.map((action) => (
              <li key={action.memoryId}>
                <ForgetAction action={action} />
              </li>
            ))}
          </ul>
        )}
        {msg.links?.map((link) => (
          <Button key={link.href} asChild variant="secondary" className="self-start">
            <Link href={link.href}>
              {link.label}
              <ArrowRight aria-hidden="true" />
            </Link>
          </Button>
        ))}
        <span className="text-[0.75rem] text-fg-muted">{meta}</span>
      </div>
    </motion.div>
  );
}

/**
 * "Forget: {label}" under a reply that saved something. Optimistic: shows "Forgotten" at once and
 * rolls back if the server says no. "Keep" just dismisses the buttons.
 */
function ForgetAction({ action }: { action: ChatAction }) {
  const toast = useToast();
  const [phase, setPhase] = useState<"idle" | "forgotten" | "kept">(action.done ? "forgotten" : "idle");

  const forget = async () => {
    setPhase("forgotten");
    const res = await api.forgetMemory(action.memoryId);
    if (res.ok) return;
    setPhase("idle");
    toast({ title: "Couldn't forget that", description: res.error, tone: "danger" });
  };

  if (phase !== "idle") {
    return (
      <p role="status" className="inline-flex items-center gap-2 text-[0.875rem] text-fg-muted">
        <Check className="size-4 text-primary" aria-hidden="true" />
        {phase === "forgotten" ? `Forgotten: ${action.label}` : `Kept: ${action.label}`}
      </p>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button type="button" variant="secondary" size="sm" onClick={() => void forget()} className="max-w-full">
        <Trash2 aria-hidden="true" />
        <span className="truncate">Forget: {action.label}</span>
      </Button>
      <Button type="button" variant="ghost" size="sm" onClick={() => setPhase("kept")}>
        Keep
      </Button>
    </div>
  );
}

/** A to-do this message added. Editable, and Remove takes it off the list: the change is saved at once. */
function CapturedChip({
  chip,
  timeZone,
  now,
  fresh,
  delay,
  onChange,
}: {
  chip: ChatChip;
  timeZone: string;
  now: number;
  fresh: boolean;
  delay: number;
  /** Shows `next` (null: removed) while `save` runs; the old chip comes back if it fails. */
  onChange: (next: ChatChip | null, save: () => Promise<{ ok: boolean }>) => void;
}) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const due = dueText(chip, now, timeZone);

  const save = (edit: TodoEdit) => {
    setOpen(false);
    const next: ChatChip = { ...chip, label: edit.title, dueAt: edit.dueAt, dueKind: edit.dueKind };
    onChange(next, async () => {
      const res = await api.saveCommitment(chip.id, asTodo(chip), asTodo(next));
      if (res.ok) toast({ title: "To-do saved", description: next.label });
      else toast({ title: "Couldn't save that change", description: res.error, tone: "danger" });
      return res;
    });
  };

  const remove = () => {
    setOpen(false);
    onChange(null, async () => {
      const res = await api.removeCommitment(chip.id);
      if (res.ok) toast({ title: "Taken off your to-dos", description: chip.label });
      else toast({ title: "Couldn't remove that to-do", description: res.error, tone: "danger" });
      return res;
    });
  };

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger
        className={cn(
          "group inline-flex min-h-11 max-w-full cursor-pointer items-center gap-2 rounded-lg border border-border bg-surface px-3.5 py-2 text-left text-[0.875rem] shadow-sm transition-colors duration-(--duration-fast) hover:border-primary",
        )}
        aria-label={`To-do: ${chip.label}${due ? `, ${due}` : ""}. Edit`}
      >
        <ListChecks className="size-4 shrink-0 text-primary" aria-hidden="true" />
        {/* The name comes first and whole; the time drops below it when there is no room beside it. */}
        <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5">
          <span className="min-w-0 [overflow-wrap:anywhere]">
            <span className="text-fg-muted">To-do: </span>
            {fresh ? <Highlight delay={delay + 0.1}>{chip.label}</Highlight> : chip.label}
          </span>
          {due && (
            <span className="inline-flex items-center gap-1 text-fg-muted">
              <Clock className="size-3.5 shrink-0" aria-hidden="true" />
              {due}
            </span>
          )}
        </span>
        <Pencil className="size-3.5 shrink-0 text-fg-muted opacity-60 group-hover:opacity-100" aria-hidden="true" />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          sideOffset={8}
          align="start"
          collisionPadding={16}
          className="popover z-50 w-[min(22rem,calc(100vw-2rem))] rounded-lg border border-border bg-surface p-4 shadow-lg"
        >
          <TodoForm
            titleLabel="Edit to-do"
            initial={{ title: chip.label, dueAt: chip.dueAt, dueKind: chip.dueKind, recurrence: null }}
            timeZone={timeZone}
            showRepeat={false}
            submitLabel="Save"
            onSubmit={save}
            onRemove={remove}
          />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

/** The parts of a to-do a chip knows. Its repeat isn't among them, and is left alone. */
const asTodo = (c: ChatChip): Editable => ({
  title: c.label,
  dueAt: c.dueAt,
  dueKind: c.dueKind,
  recurrence: null,
  status: "open",
  snoozedUntil: null,
});
