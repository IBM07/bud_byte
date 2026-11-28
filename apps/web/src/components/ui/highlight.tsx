import { cn } from "@/lib/cn";

/**
 * BudByte's signature: a highlighter mark that swipes in from the left behind text.
 * Use it only for things BudByte remembered or the one thing that needs attention.
 *
 * Implemented as a background gradient with box-decoration-break: clone, so the mark
 * follows every line of wrapped text (an absolutely positioned block cannot). The swipe
 * animates background-size: a documented, paint-only exception to the transform/opacity
 * rule (MASTER.md §5), acceptable because it runs once on a few words.
 * Contrast is fg on highlight (>= 8:1).
 */
export function Highlight({
  children,
  className,
  delay = 0,
  animate = true,
}: {
  children: React.ReactNode;
  className?: string;
  /** Seconds before the swipe starts. */
  delay?: number;
  /** Set false to show the mark without the swipe (e.g. lists re-rendering). */
  animate?: boolean;
}) {
  return (
    <mark
      className={cn("highlight", animate && "highlight-animate", className)}
      style={animate ? ({ "--highlight-delay": `${delay}s` } as React.CSSProperties) : undefined}
    >
      {children}
    </mark>
  );
}
