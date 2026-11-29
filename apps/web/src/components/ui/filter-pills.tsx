"use client";

import { motion } from "motion/react";
import { useRef } from "react";

import { cn } from "@/lib/cn";
import { spring } from "@/lib/motion";

export type FilterOption<T extends string> = { value: T; label: string; count?: number };

/**
 * Single-choice filter as an ARIA radio group: one tab stop, arrow keys move and
 * select (roving tabindex), and the active pill slides between options. Scrolls
 * sideways on phones instead of wrapping into several rows.
 */
export function FilterPills<T extends string>({
  label,
  options,
  value,
  onChange,
  layoutId,
  className,
}: {
  label: string;
  options: FilterOption<T>[];
  value: T;
  onChange: (value: T) => void;
  /** Unique per page, so two filter groups don't share one sliding pill. */
  layoutId: string;
  className?: string;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);

  const onKeyDown = (e: React.KeyboardEvent, index: number) => {
    // Alt/Ctrl/Meta + arrow belong to the browser (Alt+Left is Back).
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    const jump = e.key === "Home" ? 0 : e.key === "End" ? options.length - 1 : null;
    if (!step && jump === null) return;
    e.preventDefault();
    const next = jump ?? (index + step + options.length) % options.length;
    onChange(options[next].value);
    refs.current[next]?.focus();
  };

  return (
    <div
      role="radiogroup"
      aria-label={label}
      className={cn(
        "-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] max-sm:scroll-fade-x sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0 sm:pb-0",
        className,
      )}
    >
      {options.map((o, i) => {
        const active = o.value === value;
        return (
          <button
            key={o.value}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="radio"
            aria-checked={active}
            tabIndex={active ? 0 : -1}
            onClick={() => onChange(o.value)}
            onKeyDown={(e) => onKeyDown(e, i)}
            className={cn(
              "relative inline-flex min-h-10 shrink-0 cursor-pointer items-center gap-1.5 rounded-full border px-3.5 text-[0.9375rem] font-medium transition-colors duration-(--duration-fast)",
              active ? "border-primary text-on-primary" : "border-border bg-surface text-fg-muted hover:text-fg",
            )}
          >
            {active && (
              <motion.span layoutId={layoutId} className="absolute inset-0 rounded-full bg-primary" transition={spring.snappy} />
            )}
            <span className="relative">{o.label}</span>
            {o.count !== undefined && (
              <span className={cn("relative tabular-nums", active ? "opacity-80" : "opacity-70")}>{o.count}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}
