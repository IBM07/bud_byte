"use client";

import { BellOff, CalendarClock, Check, GripVertical, RotateCcw } from "lucide-react";
import { AnimatePresence, LayoutGroup, motion, useDragControls, type PanInfo } from "motion/react";
import { DropdownMenu } from "radix-ui";
import { useRef, useState } from "react";

import { TodoRow } from "@/components/todos/todo-row";
import { useEdgeScroll } from "@/components/todos/use-edge-scroll";
import { useTodos } from "@/components/todos/use-todos";
import { Chip } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/cn";
import { actions } from "@/lib/data/actions";
import type { Commitment } from "@/lib/data/types";
import { duration, spring } from "@/lib/motion";
import {
  COLUMN_TARGET,
  COLUMNS,
  TARGET_LABEL,
  columnOf,
  planMove,
  sortForColumn,
  type Column,
  type MoveTarget,
} from "@/lib/todos";

/** Which board column is under a drag point (page coordinates from Motion). */
function columnAt(point: { x: number; y: number }): Column | null {
  const els = document.elementsFromPoint(point.x - window.scrollX, point.y - window.scrollY);
  const col = els.find((el): el is HTMLElement => el instanceof HTMLElement && !!el.dataset.column);
  return (col?.dataset.column as Column | undefined) ?? null;
}

/**
 * Today / Upcoming / Done. Drag a card by its grip to another column to reschedule it
 * (Motion layoutId animates it into place); holding it near the top or bottom of the
 * window scrolls the page, so stacked columns on phones are reachable. Every card also
 * has a "Move" menu, which is the keyboard and screen-reader path to the same moves.
 */
export function TodoBoard({ initial, timeZone, now }: { initial: Commitment[]; timeZone: string; now: number }) {
  const { todos, setTodos, toggle } = useTodos(initial);
  const [over, setOver] = useState<Column | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const toast = useToast();

  const move = async (todo: Commitment, target: MoveTarget) => {
    // Use the real clock for the move itself; `now` is only for rendering.
    const patch = planMove(todo, target, Date.now());
    const before = todos;
    setTodos((list) => list.map((t) => (t.id === todo.id ? { ...t, ...patch } : t)));
    setAnnouncement(`Moved "${todo.title}" to ${TARGET_LABEL[target]}.`);
    const res = await actions.updateCommitment(todo.id, patch);
    if (!res.ok) {
      setTodos(before);
      toast({ title: "Couldn't move that to-do", description: "Check your connection and try again.", tone: "danger" });
      return;
    }
    toast({
      title: target === "done" ? "Nice, that's done" : `Moved to ${TARGET_LABEL[target].toLowerCase()}`,
      description: todo.title,
      action: {
        label: "Undo",
        onClick: () => {
          setTodos((list) => list.map((t) => (t.id === todo.id ? todo : t)));
          void actions.updateCommitment(todo.id, { dueAt: todo.dueAt, status: todo.status, completedAt: todo.completedAt });
        },
      },
    });
  };

  const drop = (todo: Commitment, column: Column | null) => {
    setOver(null);
    if (!column || column === columnOf(todo, now)) return;
    void move(todo, COLUMN_TARGET[column]);
  };

  return (
    <LayoutGroup>
      <p className="sr-only" aria-live="polite">
        {announcement}
      </p>
      <div className="grid items-start gap-6 xl:grid-cols-3 xl:gap-5">
        {COLUMNS.map((col) => {
          const items = todos.filter((t) => columnOf(t, now) === col.id).sort(sortForColumn(col.id));
          return (
            <section
              key={col.id}
              data-column={col.id}
              aria-labelledby={`col-${col.id}`}
              className={cn(
                "rounded-lg border-2 border-transparent bg-surface-2/60 p-3 transition-colors duration-(--duration-fast) sm:p-4",
                over === col.id && "border-primary bg-primary-soft",
              )}
            >
              <header className="mb-3 flex items-baseline justify-between gap-3 px-1">
                <h2 id={`col-${col.id}`} className="text-[1.1875rem] font-bold">
                  {col.title}
                </h2>
                <span className="text-[0.9375rem] tabular-nums text-fg-muted">
                  <span aria-hidden="true">{items.length}</span>
                  <span className="sr-only">{items.length} to-dos</span>
                </span>
              </header>
              <ul className="flex min-h-24 flex-col gap-2">
                <AnimatePresence initial={false} mode="popLayout">
                  {items.map((todo) => (
                    <BoardCard
                      key={todo.id}
                      todo={todo}
                      column={col.id}
                      timeZone={timeZone}
                      now={now}
                      onToggle={toggle}
                      onMove={move}
                      onDragOver={setOver}
                      onDrop={drop}
                    />
                  ))}
                </AnimatePresence>
                {items.length === 0 && (
                  <li className="rounded-md border border-dashed border-border px-3 py-4 text-[0.9375rem] text-fg-muted">
                    {col.empty}
                  </li>
                )}
              </ul>
            </section>
          );
        })}
      </div>
    </LayoutGroup>
  );
}

function BoardCard({
  todo,
  column,
  timeZone,
  now,
  onToggle,
  onMove,
  onDragOver,
  onDrop,
}: {
  todo: Commitment;
  column: Column;
  timeZone: string;
  now: number;
  onToggle: (t: Commitment) => void;
  onMove: (t: Commitment, target: MoveTarget) => void;
  onDragOver: (c: Column | null) => void;
  onDrop: (t: Commitment, c: Column | null) => void;
}) {
  const controls = useDragControls();
  const lastOver = useRef<Column | null>(null);

  const edgeScroll = useEdgeScroll();

  // Motion also calls this while edge auto-scroll moves the page under a still pointer.
  const onDrag = (_: unknown, info: PanInfo) => {
    const c = columnAt(info.point);
    // Only re-render the board when the hovered column actually changes.
    if (c !== lastOver.current) {
      lastOver.current = c;
      onDragOver(c);
    }
    edgeScroll.update(info.point);
  };

  return (
    <motion.li
      layout
      layoutId={todo.id}
      drag
      dragControls={controls}
      dragListener={false}
      dragSnapToOrigin
      dragMomentum={false}
      onDrag={onDrag}
      onDragEnd={(_, info) => {
        edgeScroll.stop();
        lastOver.current = null;
        onDrop(todo, columnAt(info.point));
      }}
      whileDrag={{ scale: 1.03, zIndex: 50, boxShadow: "var(--shadow-lg)", cursor: "grabbing" }}
      initial={{ opacity: 0, scale: 0.97 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.95, transition: { duration: duration.fast } }}
      transition={spring.gentle}
      className="relative flex items-start gap-1 rounded-md border border-border bg-surface px-1 shadow-sm"
    >
      {/* Drag handle: pointer only. Keyboard users get the same moves from the menu. */}
      <div
        aria-hidden="true"
        title="Drag to move"
        data-testid="drag-handle"
        onPointerDown={(e) => {
          // Stop the browser starting a text selection (or a native drag of selected
          // text), which would cancel the pointer stream and swallow the drag.
          e.preventDefault();
          controls.start(e);
        }}
        className="mt-3 grid h-9 w-5 shrink-0 cursor-grab touch-none select-none place-items-center rounded-sm text-fg-muted hover:bg-surface-2 hover:text-fg active:cursor-grabbing"
      >
        <GripVertical className="size-4" />
      </div>
      <div className="min-w-0 flex-1">
        <TodoRow todo={todo} timeZone={timeZone} onToggle={onToggle} now={now} showDay={column === "upcoming"} />
        {todo.status === "snoozed" && (
          <Chip className="-mt-1 mb-3 ml-10">
            <BellOff aria-hidden="true" />
            Snoozed
          </Chip>
        )}
      </div>
      <MoveMenu todo={todo} column={column} onMove={onMove} />
    </motion.li>
  );
}

function MoveMenu({
  todo,
  column,
  onMove,
}: {
  todo: Commitment;
  column: Column;
  onMove: (t: Commitment, target: MoveTarget) => void;
}) {
  const targets: MoveTarget[] =
    column === "done" ? ["today", "tomorrow"] : (["today", "tomorrow", "next-week", "no-date"] as MoveTarget[]).filter(
      (t) => !(t === "today" && column === "today") && !(t === "no-date" && todo.dueAt === null),
    );

  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger
        aria-label={`Move "${todo.title}"`}
        title="Move"
        className="mt-1.5 grid size-11 shrink-0 cursor-pointer place-items-center rounded-md text-fg-muted transition-colors duration-(--duration-fast) hover:bg-surface-2 hover:text-fg data-[state=open]:bg-surface-2 data-[state=open]:text-fg"
      >
        <CalendarClock className="size-[1.1rem]" aria-hidden="true" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={4}
          className="menu z-50 min-w-48 rounded-md border border-border bg-surface p-1 shadow-lg"
        >
          <DropdownMenu.Label className="px-3 pb-1 pt-2 text-[0.8125rem] font-medium text-fg-muted">
            {column === "done" ? "Not done yet? Move to" : "Move to"}
          </DropdownMenu.Label>
          {targets.map((t) => (
            <DropdownMenu.Item
              key={t}
              onSelect={() => onMove(todo, t)}
              className="flex min-h-11 cursor-pointer items-center rounded-sm px-3 outline-none data-highlighted:bg-surface-2"
            >
              {column === "done" && <RotateCcw className="mr-2 size-4 text-fg-muted" aria-hidden="true" />}
              {TARGET_LABEL[t]}
            </DropdownMenu.Item>
          ))}
          {column !== "done" && (
            <>
              <DropdownMenu.Separator className="my-1 h-px bg-border" />
              <DropdownMenu.Item
                onSelect={() => onMove(todo, "done")}
                className="flex min-h-11 cursor-pointer items-center gap-2 rounded-sm px-3 text-success outline-none data-highlighted:bg-success-soft"
              >
                <Check className="size-4" aria-hidden="true" />
                Mark done
              </DropdownMenu.Item>
            </>
          )}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
