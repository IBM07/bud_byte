"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { motion } from "motion/react";
import { useTheme } from "next-themes";
import { useId, useRef, useSyncExternalStore } from "react";
import { flushSync } from "react-dom";

import { cn } from "@/lib/cn";
import { spring } from "@/lib/motion";

const OPTIONS = [
  { value: "light", label: "Light", Icon: Sun },
  { value: "system", label: "System", Icon: Monitor },
  { value: "dark", label: "Dark", Icon: Moon },
] as const;

const subscribe = () => () => {};

let themeSwitch = 0;

type ViewTransitionDoc = Document & { startViewTransition?: (cb: () => void) => { finished: Promise<void> } };

/**
 * Switch theme with a View Transition: the new theme opens as a circle from the pressed
 * control (CSS in globals.css, `html.theme-vt`). Plain switch when the browser lacks
 * View Transitions or the user prefers reduced motion.
 */
function switchTheme(setTheme: (t: string) => void, value: string, from: HTMLElement) {
  const doc = document as ViewTransitionDoc;
  if (!doc.startViewTransition || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    setTheme(value);
    return;
  }
  const r = from.getBoundingClientRect();
  const x = r.left + r.width / 2;
  const y = r.top + r.height / 2;
  const root = document.documentElement;
  root.style.setProperty("--vt-x", `${x}px`);
  root.style.setProperty("--vt-y", `${y}px`);
  root.style.setProperty("--vt-r", `${Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y))}px`);
  root.classList.add("theme-vt");
  // A second click skips the first transition; only the latest one may clear the class.
  const token = ++themeSwitch;
  const vt = doc.startViewTransition(() => flushSync(() => setTheme(value)));
  vt.finished.finally(() => {
    if (token === themeSwitch) root.classList.remove("theme-vt");
  });
}

/**
 * Three-way theme switch (light / system / dark) as an ARIA radio group: one tab stop,
 * arrow keys (and Home / End) move and select, like `FilterPills`.
 */
export function ThemeToggle({ className }: { className?: string }) {
  const { theme, setTheme } = useTheme();
  // The theme is only known on the client; render a neutral state on the server.
  const mounted = useSyncExternalStore(subscribe, () => true, () => false);
  const current = mounted ? theme : undefined;
  // Unique per instance: the sidebar and Settings can both show a switch.
  const pillId = `theme-toggle-pill-${useId()}`;
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  // The checked option is the tab stop; before the theme is known, the first one is.
  const tabStop = Math.max(0, OPTIONS.findIndex((o) => o.value === current));

  const onKeyDown = (e: React.KeyboardEvent, index: number) => {
    // Alt/Ctrl/Meta + arrow belong to the browser (Alt+Left is Back).
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    const jump = e.key === "Home" ? 0 : e.key === "End" ? OPTIONS.length - 1 : null;
    if (!step && jump === null) return;
    e.preventDefault();
    const next = jump ?? (index + step + OPTIONS.length) % OPTIONS.length;
    const el = refs.current[next];
    if (!el) return;
    el.focus();
    if (OPTIONS[next].value !== current) switchTheme(setTheme, OPTIONS[next].value, el);
  };

  return (
    <div
      role="radiogroup"
      aria-label="Theme"
      className={cn("inline-flex rounded-full border border-border bg-surface-2 p-1", className)}
    >
      {OPTIONS.map(({ value, label, Icon }, i) => {
        const active = current === value;
        return (
          <button
            key={value}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="radio"
            aria-checked={active}
            aria-label={label}
            title={label}
            tabIndex={i === tabStop ? 0 : -1}
            onKeyDown={(e) => onKeyDown(e, i)}
            onClick={(e) => value !== current && switchTheme(setTheme, value, e.currentTarget)}
            className="relative grid size-9 cursor-pointer place-items-center rounded-full text-fg-muted transition-colors duration-(--duration-fast) hover:text-fg aria-checked:text-fg"
          >
            {active && (
              <motion.span
                layoutId={pillId}
                className="absolute inset-0 rounded-full bg-surface shadow-sm"
                transition={spring.snappy}
              />
            )}
            <Icon className="relative size-4" aria-hidden="true" />
          </button>
        );
      })}
    </div>
  );
}
