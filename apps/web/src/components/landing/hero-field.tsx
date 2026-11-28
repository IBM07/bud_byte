"use client";

import { useTheme } from "next-themes";
import dynamic from "next/dynamic";
import { useEffect, useState } from "react";

import { cn } from "@/lib/cn";

import { SCRAPS } from "./scraps";
import { SET_PIECE_QUERY, useMedia } from "./use-media";

const HeroScene = dynamic(() => import("./hero-scene"), { ssr: false });


let webgl: boolean | undefined;
/** Checked once per page; the probe context is released so it doesn't count against the browser's live-context cap. */
function canUseWebGL() {
  if (webgl !== undefined) return webgl;
  try {
    const gl = document.createElement("canvas").getContext("webgl2") ?? document.createElement("canvas").getContext("webgl");
    gl?.getExtension("WEBGL_lose_context")?.loseContext();
    webgl = !!gl;
  } catch {
    webgl = false;
  }
  return webgl;
}

function saveData() {
  const nav = navigator as Navigator & { connection?: { saveData?: boolean } };
  return nav.connection?.saveData === true;
}

/**
 * The hero's background. First paint is HTML paper scraps (server-rendered, zero JS
 * cost to LCP). On capable devices the 3D field loads after the browser goes idle and
 * crossfades in on its first rendered frame.
 */
export function HeroField({ className }: { className?: string }) {
  // Desktop (the full-bleed overlay layout) with motion allowed. Phones and tablets show
  // the scraps as a band above the headline, where HTML reads better than a tiny 3D field.
  const wide = useMedia(SET_PIECE_QUERY);
  const { resolvedTheme } = useTheme();
  const [load, setLoad] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!wide || load || saveData() || !canUseWebGL()) return;
    const ric = window.requestIdleCallback ?? ((cb: () => void) => window.setTimeout(cb, 600));
    const cic = window.cancelIdleCallback ?? window.clearTimeout;
    const id = ric(() => setLoad(true), { timeout: 1800 });
    return () => cic(id);
  }, [wide, load]);

  const show3d = wide && load;
  // A new scene mount starts un-ready: crossing below 1024px and back must not hide the
  // poster before the new scene's first frame (React's "adjust state on prop change").
  const [prevShow3d, setPrevShow3d] = useState(show3d);
  if (prevShow3d !== show3d) {
    setPrevShow3d(show3d);
    if (!show3d) setReady(false);
  }

  return (
    <div className={cn("pointer-events-none overflow-hidden", className)} aria-hidden="true">
      <div
        className={cn(
          "absolute inset-0 transition-opacity duration-700 ease-out",
          show3d && ready ? "opacity-0" : "opacity-100",
        )}
      >
        {SCRAPS.map((s, i) => (
          <span
            key={s.text}
            className={cn(
              "scrap absolute left-(--ml) top-(--mt) lg:left-(--l) lg:top-(--t) w-max max-w-[11rem] rounded-[0.55rem] bg-paper px-3.5 py-2.5 text-[0.9375rem] font-medium leading-snug text-paper-ink shadow-md sm:max-w-[13rem] sm:text-[1rem]",
              !s.m && "hidden lg:block",
              s.p[2] < -2 && "opacity-60",
            )}
            style={
              {
                "--l": `${s.left}%`,
                "--t": `${s.top}%`,
                "--ml": `${s.m?.[0] ?? s.left}%`,
                "--mt": `${s.m?.[1] ?? s.top}%`,
                rotate: `${-s.rz}rad`,
                "--i": i,
              } as React.CSSProperties
            }
          >
            {s.hero ? <mark className="highlight highlight-animate [--highlight-delay:1s]">{s.text}</mark> : s.text}
          </span>
        ))}
      </div>
      {show3d && (
        <div className={cn("absolute inset-0 transition-opacity duration-700 ease-out", ready ? "opacity-100" : "opacity-0")}>
          <HeroScene theme={resolvedTheme} onReady={() => setReady(true)} />
        </div>
      )}
    </div>
  );
}
