import { cn } from "@/lib/cn";

import { RestStill } from "./story/rest-still";
import { EPILOGUE } from "./story/chapters";
import { dock } from "./story/story";

/**
 * One scroll "station" after the story: a tall region holding a paper card docked at the
 * bottom of the screen like the story cards, with the fixed 3D world visible above it. The
 * engine reads `data-station`. Reduced motion: natural height, no pinning.
 *
 * The dock sits at the station's top (no padding), so it is pinned for the whole time the
 * fader shows its card: from the station's top reaching --hold until its end reaches the
 * bottom of the screen.
 */
export function Station({
  as: Tag = "section",
  id,
  domId,
  height = 120,
  className,
  children,
  ...rest
}: {
  as?: "section" | "li";
  id: string;
  /** The element id (anchors / skip link), when the station needs one. */
  domId?: string;
  height?: number;
  className?: string;
  children: React.ReactNode;
} & Omit<React.HTMLAttributes<HTMLElement>, "className" | "id">) {
  // The station's slice of page progress q, for the card fader (story-runtime.tsx).
  const i = EPILOGUE.findIndex((x) => x.id === id);
  const q = i < 0 ? {} : { "data-qcard": "", "data-q0": (i / EPILOGUE.length).toFixed(4), "data-q1": ((i + 1) / EPILOGUE.length).toFixed(4) };
  return (
    <Tag
      {...rest}
      {...q}
      id={domId}
      data-station={id}
      className={cn(
        "pointer-events-none relative z-10 px-(--edge) motion-safe:h-(--sh) motion-reduce:flex motion-reduce:flex-col motion-reduce:py-4 side:w-(--col) side:pr-5",
        className,
      )}
      style={{ "--sh": `${height}svh` } as React.CSSProperties}
    >
      <div data-dock="" className={dock}>
        {children}
      </div>
      {/* After the dock: CSS reads the first child. */}
      <RestStill name={`st-${id}`} />
    </Tag>
  );
}

/** Shared card tweak for tall station cards (data-tall): 45% of the screen at most, then scrolls. */
export const stationScroll = "motion-safe:max-h-[calc(45svh-0.75rem)] overflow-auto overscroll-contain side:motion-safe:max-h-[calc(100svh-var(--hold)-2.5rem)]";
