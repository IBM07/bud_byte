"use client";

import { Check, CheckCheck, Monitor, ShieldCheck, TimerOff, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { useEffect, useEffectEvent, useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { TierBadge } from "@/components/ui/tier-badge";
import { useToast } from "@/components/ui/toast";
import { mergeApprovals } from "@/lib/approvals";
import { cn } from "@/lib/cn";
import { actions } from "@/lib/data/actions";
import type { Approval } from "@/lib/data/types";
import { duration, spring } from "@/lib/motion";
import { TIERS } from "@/lib/tiers";
import { useFresh } from "@/lib/use-fresh";

type Outcome = "approved" | "denied" | "expired" | "already";
type Decided = Approval & { outcome: Outcome; alwaysAllow: boolean };
type Lists = { pending: Approval[]; decided: Decided[] };

/** How often the page asks for new requests while someone looks at it. */
const CHECK_EVERY_MS = 5_000;

/** The server's clock, ticking once a second. The browser's own may be wrong. */
function useServerNow(initial: number) {
  const [now, setNow] = useState(initial);
  const offset = useRef({ of: 0, ms: 0 });
  useEffect(() => {
    // Runs again when a kept page comes back, still with the old time: keep the offset then.
    if (offset.current.of !== initial) offset.current = { of: initial, ms: initial - Date.now() };
    const id = setInterval(() => setNow(Date.now() + offset.current.ms), 1000);
    return () => clearInterval(id);
  }, [initial]);
  return { now, read: () => Date.now() + offset.current.ms };
}

const remainingMs = (a: Approval, now: number) => new Date(a.expiresAt).getTime() - now;
const as = (a: Approval, outcome: Outcome, alwaysAllow = false): Decided => ({ ...a, outcome, alwaysAllow });

export function ApprovalList({ initial, now: serverNow }: { initial: Approval[]; now: number }) {
  const [{ pending, decided }, setLists] = useState<Lists>({ pending: initial, decided: [] });
  const { now, read } = useServerNow(serverNow);
  const checked = useRef(serverNow);
  // Ids this page is answering or has answered: a list asked for before that must not bring them back.
  const mine = useRef(new Set<string>());
  const toast = useToast();

  const take = (fresh: Approval[], at: number) => {
    const last = checked.current;
    checked.current = at;
    setLists((lists) => {
      const settled = new Set([...mine.current, ...lists.decided.map((d) => d.id)]);
      const answering = lists.pending.filter((a) => settled.has(a.id));
      const { waiting, answered } = mergeApprovals(
        lists.pending.filter((a) => !settled.has(a.id)),
        fresh.filter((a) => !settled.has(a.id)),
        { now: at, checked: last },
      );
      return { pending: [...answering, ...waiting], decided: [...answered.map((a) => as(a, "already")), ...lists.decided] };
    });
  };
  useFresh(initial, (fresh) => take(fresh, serverNow));

  const check = useEffectEvent(async () => {
    if (document.visibilityState !== "visible") return;
    const res = await actions.waitingApprovals();
    if (res.ok) take(res.approvals, read()); // a failed check just waits for the next one
  });
  useEffect(() => {
    const now = () => void check();
    const id = setInterval(now, CHECK_EVERY_MS);
    window.addEventListener("focus", now);
    document.addEventListener("visibilitychange", now);
    return () => {
      clearInterval(id);
      window.removeEventListener("focus", now);
      document.removeEventListener("visibilitychange", now);
    };
  }, []);

  const drop = (a: Approval, row?: Decided) =>
    setLists((lists) => ({
      pending: lists.pending.filter((x) => x.id !== a.id),
      decided: row ? [row, ...lists.decided.filter((x) => x.id !== a.id)] : lists.decided,
    }));

  /** Sends the answer. Returns what to say on the card when the question stays open. */
  const answer = async (a: Approval, approve: boolean, always: boolean): Promise<string | null> => {
    mine.current.add(a.id);
    const res = await actions.decideApproval(a.id, approve, always);
    if (!res.ok) {
      if (res.gone) {
        drop(a);
        toast({ title: a.summary, description: res.error, tone: "danger" });
        return null;
      }
      mine.current.delete(a.id);
      return res.error;
    }
    switch (res.status) {
      case "approved":
        drop(a, as(a, "approved", always));
        toast({
          title: "Approved",
          description: `${a.summary}.${always ? " BudByte won't ask again for this." : ""}`,
        });
        return null;
      case "denied":
        drop(a, as(a, "denied"));
        toast({ title: "Denied. BudByte won't do it.", description: a.summary });
        return null;
      case "already":
      case "expired":
        drop(a, as(a, res.status));
        return null;
      default: // the PC is offline, paused or removed
        mine.current.delete(a.id);
        return res.message;
    }
  };

  const waiting = pending.filter((a) => remainingMs(a, now) > 0).length;

  return (
    <div className="flex flex-col gap-10">
      <section aria-labelledby="pending-title">
        <div className="mb-3 flex items-baseline justify-between gap-3">
          <h2 id="pending-title" className="text-[1.4375rem] font-bold">
            Waiting for you
          </h2>
          <p className="text-[0.9375rem] text-fg-muted" aria-live="polite">
            {waiting === 0 ? "Nothing waiting" : waiting === 1 ? "1 request" : `${waiting} requests`}
          </p>
        </div>

        {pending.length === 0 ? (
          <EmptyState icon={ShieldCheck} title="Nothing waiting for you">
            Ask BudByte to do something on your PC, in Chat or on Telegram. The request shows up in both places.
          </EmptyState>
        ) : (
          <ul className="flex flex-col gap-4">
            <AnimatePresence initial={false} mode="popLayout">
              {pending.map((a) => (
                <motion.li
                  key={a.id}
                  layout
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, scale: 0.96, transition: { duration: duration.base } }}
                  transition={spring.gentle}
                >
                  <ApprovalCard approval={a} now={now} onAnswer={answer} onDismiss={drop} />
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        )}
      </section>

      {decided.length > 0 && (
        <section aria-labelledby="decided-title">
          <h2 id="decided-title" className="mb-3 text-[1.1875rem] font-bold">
            Decided just now
          </h2>
          <ul className="divide-y divide-border rounded-lg border border-border bg-surface">
            <AnimatePresence initial={false}>
              {decided.map((d) => (
                <motion.li
                  key={d.id}
                  layout
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: "auto" }}
                  exit={{ opacity: 0, height: 0 }}
                  transition={spring.gentle}
                  className="overflow-hidden"
                >
                  <div className="flex items-center justify-between gap-3 px-4 py-3">
                    <span className="min-w-0">
                      <span className="block font-medium">{d.summary}</span>
                      <span className="block text-[0.875rem] text-fg-muted">
                        {d.device}
                        {d.alwaysAllow && ", always allowed from now on"}
                      </span>
                    </span>
                    <OutcomeChip outcome={d.outcome} />
                  </div>
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
          <p className="mt-2 text-[0.875rem] text-fg-muted">
            Results show up in{" "}
            <Link href="/activity" className="font-medium text-primary underline-offset-4 hover:underline">
              Activity
            </Link>
            .
          </p>
        </section>
      )}
    </div>
  );
}

function OutcomeChip({ outcome }: { outcome: Outcome }) {
  if (outcome === "approved")
    return (
      <Chip tone="success">
        <Check aria-hidden="true" />
        Approved
      </Chip>
    );
  if (outcome === "denied")
    return (
      <Chip>
        <X aria-hidden="true" />
        Denied
      </Chip>
    );
  if (outcome === "already")
    return (
      <Chip>
        <CheckCheck aria-hidden="true" />
        Already answered
      </Chip>
    );
  return (
    <Chip>
      <TimerOff aria-hidden="true" />
      Expired
    </Chip>
  );
}

function formatClock(ms: number) {
  const s = Math.max(0, Math.ceil(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function ApprovalCard({
  approval: a,
  now,
  onAnswer,
  onDismiss,
}: {
  approval: Approval;
  now: number;
  onAnswer: (a: Approval, approve: boolean, always: boolean) => Promise<string | null>;
  onDismiss: (a: Approval) => void;
}) {
  const [alwaysAllow, setAlwaysAllow] = useState(false);
  const [sending, setSending] = useState<"approve" | "deny" | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const checkboxId = useId();
  const titleId = useId();
  const left = remainingMs(a, now);
  const total = new Date(a.expiresAt).getTime() - new Date(a.requestedAt).getTime();
  const expired = left <= 0;
  const urgent = !expired && left < 2 * 60_000;
  const minutes = Math.max(1, Math.ceil(left / 60_000));

  const send = async (approve: boolean) => {
    setSending(approve ? "approve" : "deny");
    setProblem(null);
    setProblem(await onAnswer(a, approve, approve && alwaysAllow));
    setSending(null);
  };

  return (
    <article
      aria-labelledby={titleId}
      className={cn(
        "rounded-lg border bg-surface p-5 shadow-sm sm:p-6",
        expired ? "border-border opacity-80" : a.tier >= 2 ? "border-warning/40" : "border-border",
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <TierBadge tier={a.tier} />
          <h3 id={titleId} className="mt-2 text-[1.3125rem] font-bold leading-tight">
            {a.summary}
          </h3>
        </div>
        <div className="sm:text-right">
          {expired ? (
            <span className="inline-flex items-center gap-1.5 font-medium text-fg-muted">
              <TimerOff className="size-4" aria-hidden="true" />
              Expired
            </span>
          ) : (
            <>
              <span className={cn("text-[0.875rem]", urgent ? "font-medium text-danger" : "text-fg-muted")}>
                <span aria-hidden="true">
                  Expires in <span className="font-mono tabular-nums">{formatClock(left)}</span>
                </span>
                {/* Changes once a minute, so screen readers aren't told every second. */}
                <span className="sr-only">
                  Expires in {minutes} {minutes === 1 ? "minute" : "minutes"}
                </span>
              </span>
              <div className="mt-1.5 h-1 w-28 overflow-hidden rounded-full bg-surface-2 sm:ml-auto" aria-hidden="true">
                <div
                  className={cn(
                    "h-full origin-left rounded-full transition-transform duration-1000 ease-linear motion-reduce:transition-none",
                    urgent ? "bg-danger" : "bg-primary",
                  )}
                  style={{ transform: `scaleX(${Math.max(0, left / total)})` }}
                />
              </div>
            </>
          )}
        </div>
      </div>

      <dl className="mt-4 grid gap-x-3 gap-y-1 text-[0.9375rem] sm:grid-cols-[7rem_1fr] sm:gap-y-3">
        <dt className="font-medium text-fg-muted">What happens</dt>
        <dd className="min-w-0">
          <code className="block overflow-x-auto whitespace-pre rounded-md bg-surface-2 px-3 py-2 font-mono text-[0.875rem]">
            {a.detail}
          </code>
          <p className={cn("mt-1.5", a.tier >= 2 ? "text-warning" : "text-fg-muted")}>{TIERS[a.tier].meaning}</p>
        </dd>
        <dt className="mt-3 font-medium text-fg-muted sm:mt-0">Where</dt>
        <dd className="inline-flex items-center gap-1.5">
          <Monitor className="size-4 text-fg-muted" aria-hidden="true" />
          {a.device}
        </dd>
        <dt className="mt-3 font-medium text-fg-muted sm:mt-0">Why</dt>
        <dd>{a.reason}</dd>
      </dl>

      {problem && !expired && (
        <p role="alert" className="mt-4 text-[0.9375rem] text-danger">
          {problem}
        </p>
      )}

      {expired ? (
        <div className="mt-5 flex flex-wrap items-center gap-2">
          <p className="mr-auto text-fg-muted">This request timed out, so BudByte didn&apos;t do it.</p>
          <Button variant="secondary" size="sm" asChild>
            <Link href="/chat">Ask again in Chat</Link>
          </Button>
          <Button variant="ghost" size="sm" onClick={() => onDismiss(a)}>
            Dismiss
          </Button>
        </div>
      ) : (
        <div className="mt-5 flex flex-wrap items-center gap-3">
          <Button onClick={() => void send(true)} disabled={sending !== null}>
            <Check aria-hidden="true" />
            {sending === "approve" ? "Approving…" : "Approve"}
          </Button>
          <Button variant="secondary" onClick={() => void send(false)} disabled={sending !== null}>
            <X aria-hidden="true" />
            {sending === "deny" ? "Denying…" : "Deny"}
          </Button>
          {a.tier === 1 && (
            <label htmlFor={checkboxId} className="flex min-h-11 cursor-pointer items-center gap-2 text-[0.9375rem]">
              <input
                id={checkboxId}
                type="checkbox"
                checked={alwaysAllow}
                onChange={(e) => setAlwaysAllow(e.target.checked)}
                className="size-5 cursor-pointer accent-(--primary)"
              />
              Always allow this on {a.device}
            </label>
          )}
        </div>
      )}
    </article>
  );
}
