import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/primitives";
import { getTodos } from "@/lib/data";
import { COLUMNS } from "@/lib/todos";

import { TodoBoard } from "./todo-board";

export const metadata: Metadata = { title: "To-dos" };

export default function TodosPage() {
  return (
    // data-wide lets the app layout give the board's three columns more room.
    <div data-wide>
      <PageHeader
        title="To-dos"
        description="Everything you've asked BudByte to keep track of. Drag a to-do by its handle to another column, or use its calendar button to move it."
      />
      <Suspense fallback={<BoardSkeleton />}>
        <BoardContent />
      </Suspense>
    </div>
  );
}

async function BoardContent() {
  const data = await getTodos();
  return <TodoBoard initial={data.todos} timeZone={data.timezone} now={data.now} olderDone={data.olderDone} />;
}

function BoardSkeleton() {
  return (
    <div className="grid gap-6 xl:grid-cols-3 xl:gap-5" aria-busy="true" aria-label="Loading to-dos">
      {COLUMNS.map((c) => (
        <div key={c.id} className="flex flex-col gap-2 rounded-lg bg-surface-2/60 p-3 sm:p-4">
          <Skeleton className="mb-2 h-6 w-24" />
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
      ))}
    </div>
  );
}
