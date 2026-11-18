import { Minus, Plus } from "lucide-react";

import { cn } from "@/lib/cn";
import { diffLines, diffStats } from "@/lib/diff";

/**
 * Line diff of two text versions. Additions use the highlighter (BudByte's "this is
 * new" mark); removals are struck through. Icons + screen-reader text carry the
 * meaning, so it never relies on colour alone.
 */
export function DiffView({
  before,
  after,
  className,
  label = "Changes",
}: {
  before: string;
  after: string;
  className?: string;
  label?: string;
}) {
  const lines = diffLines(before, after);
  const { added, removed } = diffStats(lines);
  // Collapse long unchanged runs so the eye lands on what changed.
  const visible = lines.filter((l, i) => {
    if (l.type !== "same") return true;
    const near = (d: number) => lines[i + d] && lines[i + d].type !== "same";
    return near(-1) || near(1) || l.text.startsWith("## ");
  });

  return (
    <figure className={cn("overflow-hidden rounded-md border border-border bg-surface", className)}>
      <figcaption className="flex items-center justify-between gap-3 border-b border-border bg-surface-2 px-3 py-2 text-[0.875rem] text-fg-muted">
        <span>{label}</span>
        <span className="whitespace-nowrap">
          {added} added, {removed} removed
        </span>
      </figcaption>
      <ul className="py-1 text-[0.9375rem] leading-relaxed">
        {visible.map((l, i) => (
          <li
            key={i}
            className={cn(
              "flex gap-2 px-3 py-0.5",
              l.type === "same" && "text-fg-muted",
              l.type === "removed" && "bg-danger-soft/60 text-fg-muted",
            )}
          >
            <span className="mt-1 w-4 shrink-0" aria-hidden="true">
              {l.type === "added" && <Plus className="size-3.5 text-success" />}
              {l.type === "removed" && <Minus className="size-3.5 text-danger" />}
            </span>
            <span className={cn("min-w-0 break-words", l.text.startsWith("## ") && "font-semibold")}>
              {l.type === "added" && <span className="sr-only">Added: </span>}
              {l.type === "removed" && <span className="sr-only">Removed: </span>}
              {l.type === "added" ? (
                <mark className="highlight">{l.text.replace(/^## /, "") || " "}</mark>
              ) : l.type === "removed" ? (
                <del className="decoration-danger/60">{l.text.replace(/^## /, "") || " "}</del>
              ) : (
                l.text.replace(/^## /, "") || " "
              )}
            </span>
          </li>
        ))}
      </ul>
    </figure>
  );
}
