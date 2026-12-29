"use client";

import { Check, Monitor, ShieldCheck, TimerOff, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { TierBadge } from "@/components/ui/tier-badge";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/cn";
import { actions } from "@/lib/data/actions";
import type { Approval } from "@/lib/data/types";
import { duration, spring } from "@/lib/motion";
import { TIERS } from "@/lib/tiers";

type Outcome = "approved" | "denied" | "expired";
type Decided = Approval & { outcome: Outcome; alwaysAllow: boolean };

/** Ticks once a second, starting from the server's clock so the first render matches. */
function useNow(initial: number) {
  const [now, setNow] = useState(initial);
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  return now;
}

const remainingMs = (a: Approval, now: number) => new Date(a.expiresAt).getTime() - now;

export function ApprovalList({ initial, now: serverNow }: { initial: Approval[]; now: number }) {
  const [pending, setPending] = useState(initial);
  const [decided, setDecided] = useState<Decided[]>([]);
  const now = useNow(serverNow);
  const toast = useToast();

  const resolve = async (a: Approval, outcome: Exclude<Outcome, "expired">, alwaysAllow = false) => {
    const before = { pending, decided };
    setPending((list) => list.filter((x) => x.id !== a.id));
    setDecided((list) => [{ ...a, outcome, alwaysAllow }, ...list]);
    const res = await actions.decideApproval(a.id, outcome === "approved" ? "approve" : "deny", alwaysAllow);
    if (!res.ok) {
      setPending(before.pending);
      setDecided(before.decided);
      toast({ title: "Couldn't send your answer", description: "Check your connection and try again.", tone: "danger" });
      return;
    }
    if (outcome === "approved") {
      // No Undo: the action may already be running on the device.
      toast({
        title: "Approved",
        description: `${a.summary} on ${a.device}.${alwaysAllow ? " BudByte won't ask again for this." : ""}`,
      });
    } else {
      toast({
        title: "Denied. BudByte won't do it.",
        description: a.summary,
        action: {
          label: "Undo",
          onClick: () => {
            setDecided((list) => list.filter((x) => x.id !== a.id));
            setPending((list) => (list.some((x) => x.id === a.id) ? list : [a, ...list]));
          },
        },
      });
    }
  };

  const dismissExpired = (a: Approval) => {
    setPending((list) => list.filter((x) => x.id !== a.id));
    setDecided((list) => [{ ...a, outcome: "expired", alwaysAllow: false }, ...list]);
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
            BudByte can&apos;t act on your computer yet. When it can, every request shows up here and on Telegram first.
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
                  <ApprovalCard approval={a} now={now} onResolve={resolve} onDismiss={dismissExpired} />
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
  onResolve,
  onDismiss,
}: {
  approval: Approval;
  now: number;
  onResolve: (a: Approval, outcome: "approved" | "denied", alwaysAllow?: boolean) => void;
  onDismiss: (a: Approval) => void;
}) {
  const [alwaysAllow, setAlwaysAllow] = useState(false);
  const checkboxId = useId();
  const titleId = useId();
  const left = remainingMs(a, now);
  const total = new Date(a.expiresAt).getTime() - new Date(a.requestedAt).getTime();
  const expired = left <= 0;
  const urgent = !expired && left < 2 * 60_000;
  const minutes = Math.max(1, Math.ceil(left / 60_000));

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
          <Button onClick={() => onResolve(a, "approved", alwaysAllow)}>
            <Check aria-hidden="true" />
            Approve
          </Button>
          <Button variant="secondary" onClick={() => onResolve(a, "denied")}>
            <X aria-hidden="true" />
            Deny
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
