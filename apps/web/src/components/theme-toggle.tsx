"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { motion } from "motion/react";
import { useTheme } from "next-themes";
import { useId, useSyncExternalStore } from "react";

import { cn } from "@/lib/cn";
import { spring } from "@/lib/motion";

const OPTIONS = [
  { value: "light", label: "Light", Icon: Sun },
  { value: "system", label: "System", Icon: Monitor },
  { value: "dark", label: "Dark", Icon: Moon },
] as const;

const subscribe = () => () => {};

/** Three-way theme switch (light / system / dark) as an accessible radio group. */
export function ThemeToggle({ className }: { className?: string }) {
  const { theme, setTheme } = useTheme();
  // The theme is only known on the client; render a neutral state on the server.
  const mounted = useSyncExternalStore(subscribe, () => true, () => false);
  const current = mounted ? theme : undefined;
  // Unique per instance: the sidebar and Settings can both show a switch.
  const pillId = `theme-toggle-pill-${useId()}`;

  return (
    <div
      role="radiogroup"
      aria-label="Theme"
      className={cn("inline-flex rounded-full border border-border bg-surface-2 p-1", className)}
    >
      {OPTIONS.map(({ value, label, Icon }) => {
        const active = current === value;
        return (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={active}
            aria-label={label}
            title={label}
            onClick={() => setTheme(value)}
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
