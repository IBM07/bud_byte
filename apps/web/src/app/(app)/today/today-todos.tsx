"use client";

import { CalendarCheck } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";

import { TodoRow } from "@/components/todos/todo-row";
import { useTodos } from "@/components/todos/use-todos";
import { EmptyState } from "@/components/ui/states";
import type { Commitment } from "@/lib/data/types";
import { spring, stagger } from "@/lib/motion";
import { columnOf } from "@/lib/todos";

export function TodayTodos({ initial, timeZone, now }: { initial: Commitment[]; timeZone: string; now: number }) {
  const { todos: all, toggle } = useTodos(initial);
  // Finishing a repeating to-do adds its next one to the list: that isn't for today.
  const todos = all.filter((t) => t.status === "done" || columnOf(t, now, timeZone) === "today");
  // Open items first (by time), done items sink to the bottom.
  const sorted = [...todos].sort(
    (a, b) => Number(a.status === "done") - Number(b.status === "done") || (a.dueAt ?? "").localeCompare(b.dueAt ?? ""),
  );
  const openCount = todos.filter((t) => t.status !== "done").length;

  return (
    <section aria-labelledby="today-todos">
      <div className="mb-2 flex items-baseline justify-between gap-4">
        <h2 id="today-todos" className="text-[1.4375rem] font-bold">
          Today&apos;s to-dos
        </h2>
        <Link href="/todos" className="rounded-sm text-[0.9375rem] font-medium text-primary underline-offset-4 hover:underline">
          See all
        </Link>
      </div>
      <p className="mb-2 text-fg-muted" aria-live="polite">
        {openCount === 0 ? "All clear for today." : `${openCount} left`}
      </p>

      {todos.length === 0 ? (
        <EmptyState icon={CalendarCheck} title="Nothing due today">
          Tell BudByte what you need to do, here or on Telegram, and it shows up here.
        </EmptyState>
      ) : (
        <ul className="divide-y divide-border">
          <AnimatePresence initial={false}>
            {sorted.map((todo, i) => (
              <motion.li
                key={todo.id}
                layout
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0, transition: { ...spring.gentle, delay: stagger(i) } }}
                transition={spring.gentle}
              >
                <TodoRow todo={todo} timeZone={timeZone} onToggle={toggle} now={now} />
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      )}
    </section>
  );
}
