"use client";

import { ThemeProvider as NextThemesProvider } from "next-themes";
import { MotionConfig } from "motion/react";

import { ToastProvider } from "@/components/ui/toast";

/**
 * Light / dark / system theme (class on <html>, no flash) plus global Motion config.
 * `reducedMotion="user"` makes every Motion animation honour prefers-reduced-motion:
 * transforms are dropped, opacity fades stay, so feedback is never removed.
 */
export function ThemeProvider({ children }: { children: React.ReactNode }) {
  return (
    <NextThemesProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
      <MotionConfig reducedMotion="user">
        <ToastProvider>{children}</ToastProvider>
      </MotionConfig>
    </NextThemesProvider>
  );
}
