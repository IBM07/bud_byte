"use client";

import { Check, Clock, MessageCircle, Monitor, Send } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";

import { Chip } from "@/components/ui/primitives";
import { cn } from "@/lib/cn";
import type { Channel, Commitment } from "@/lib/data/types";
import { formatDay, formatTime } from "@/lib/format";
import { duration, spring } from "@/lib/motion";

const SOURCE_ICON: Record<Channel, typeof Send> = { telegram: Send, web: MessageCircle, desktop: Monitor };

/**
 * One to-do with a big round checkbox. Completing it plays the only bouncy
 * spring in the app (positive reinforcement), then the parent may remove it.
 */
export function TodoRow({
  todo,
  timeZone,
  onToggle,
  showDay = false,
  now,
}: {
  todo: Commitment;
  timeZone: string;
  onToggle: (todo: Commitment) => void;
  showDay?: boolean;
  now: number;
}) {
  const done = todo.status === "done";
  const overdue = !done && todo.dueAt !== null && new Date(todo.dueAt).getTime() < now;
  const SourceIcon = SOURCE_ICON[todo.source];

  return (
    <div className="group flex items-start gap-3 py-3">
      <button
        type="button"
        role="checkbox"
        aria-checked={done}
        aria-label={done ? `Mark "${todo.title}" as not done` : `Mark "${todo.title}" as done`}
        onClick={() => onToggle(todo)}
        className={cn(
          "relative mt-0.5 grid size-7 shrink-0 cursor-pointer place-items-center rounded-full border-2 transition-colors duration-(--duration-fast)",
          done ? "border-success bg-success text-white dark:text-bg" : "border-border hover:border-primary",
        )}
      >
        {/* Larger invisible hit area: 44px target. */}
        <span className="absolute -inset-2" aria-hidden="true" />
        <AnimatePresence initial={false}>
          {done && (
            <motion.span
              key="tick"
              initial={{ scale: 0.3, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.6, opacity: 0, transition: { duration: duration.fast } }}
              transition={spring.bouncy}
            >
              <Check className="size-4" strokeWidth={3} aria-hidden="true" />
            </motion.span>
          )}
        </AnimatePresence>
      </button>

      <div className="min-w-0 flex-1">
        <p
          className={cn(
            "font-medium transition-colors duration-(--duration-base)",
            done && "text-fg-muted line-through decoration-fg-muted/50",
          )}
        >
          {todo.title}
        </p>
        <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[0.875rem] text-fg-muted">
          {todo.dueAt && (
            <span className={cn("inline-flex items-center gap-1 whitespace-nowrap", overdue && "font-medium text-danger")}>
              <Clock className="size-3.5" aria-hidden="true" />
              {overdue && <span>Overdue ·</span>}
              {showDay && `${formatDay(todo.dueAt, timeZone, now)}, `}
              {formatTime(todo.dueAt, timeZone)}
            </span>
          )}
          {todo.context && <Chip>{todo.context}</Chip>}
          <span className="inline-flex items-center gap-1" title={`Captured from ${todo.source}`}>
            <SourceIcon className="size-3.5" aria-hidden="true" />
            <span className="sr-only">Captured from {todo.source}</span>
          </span>
        </div>
      </div>
    </div>
  );
}
