"use client";

import { useSyncExternalStore } from "react";

/** matchMedia as a hydration-safe hook. Server (and first client render) report `false`. */
export function useMedia(query: string) {
  return useSyncExternalStore(
    (onChange) => {
      const mql = window.matchMedia(query);
      mql.addEventListener("change", onChange);
      return () => mql.removeEventListener("change", onChange);
    },
    () => window.matchMedia(query).matches,
    () => false,
  );
}

/** Desktop and motion allowed: the landing's pinned / 3D set pieces run only here. */
export const SET_PIECE_QUERY = "(min-width: 1024px) and (prefers-reduced-motion: no-preference)";
