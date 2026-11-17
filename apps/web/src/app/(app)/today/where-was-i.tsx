"use client";

import { History, RotateCcw } from "lucide-react";
import { motion } from "motion/react";

import { Button } from "@/components/ui/button";
import { Highlight } from "@/components/ui/highlight";
import { Card, Chip } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import type { Episode } from "@/lib/data/types";
import { formatRelative } from "@/lib/format";
import { spring } from "@/lib/motion";

/** The "Where was I?" card: the first thing a returning, distracted brain needs. */
export function WhereWasI({ episode, now }: { episode: Episode | null; now: number }) {
  const toast = useToast();

  if (!episode) {
    return (
      <EmptyState icon={History} title="Nothing to pick up yet">
        When you work on your PC with the BudByte app running, this card shows where you left off.
      </EmptyState>
    );
  }

  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={spring.gentle}>
      <Card className="relative overflow-hidden p-6 sm:p-8">
        <p className="flex items-center gap-2 text-[0.9375rem] text-fg-muted">
          <History className="size-4" aria-hidden="true" />
          Where you left off, {formatRelative(episode.endedAt, now)}
        </p>
        <h2 id="where-was-i" className="mt-3 text-[1.75rem] font-bold sm:text-[2.25rem]">
          <Highlight delay={0.25}>{episode.title}</Highlight>
        </h2>
        <p className="mt-4 max-w-[62ch] text-[1.0625rem]">{episode.summary}</p>

        {episode.openThreads.length > 0 && (
          <div className="mt-6">
            <h3 className="font-sans text-[0.9375rem] font-semibold [font-variation-settings:normal]">Loose ends</h3>
            <ul className="mt-2 flex flex-col gap-2">
              {episode.openThreads.map((thread) => (
                <li key={thread} className="flex items-start gap-3">
                  <span className="mt-[0.6em] size-1.5 shrink-0 rounded-full bg-primary" aria-hidden="true" />
                  {thread}
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="mt-6 flex flex-wrap items-center gap-2">
          <span className="sr-only">Apps you had open:</span>
          {episode.apps.map((app) => (
            <Chip key={app}>{app}</Chip>
          ))}
        </div>

        <div className="mt-8 flex flex-wrap gap-3">
          <Button
            size="lg"
            onClick={() =>
              toast({
                title: "Reopening your session",
                description: `In the full app, BudByte asks your PC to reopen ${episode.apps.join(", ")}.`,
              })
            }
          >
            <RotateCcw aria-hidden="true" />
            Pick up where I left off
          </Button>
        </div>
      </Card>
    </motion.div>
  );
}
