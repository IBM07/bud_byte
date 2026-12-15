import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/primitives";
import { getMemoryData } from "@/lib/data";

import { MemoryView } from "./memory-view";

export const metadata: Metadata = { title: "Memory" };

export default function MemoryPage() {
  return (
    <>
      <PageHeader
        title="Memory"
        description="Everything BudByte knows about you. Faded memories are ones it hasn't needed in a while. Pin what should never fade."
      />
      <Suspense fallback={<MemorySkeleton />}>
        <MemoryContent />
      </Suspense>
    </>
  );
}

async function MemoryContent() {
  const data = await getMemoryData();
  return (
    <>
      {data.truncated && (
        <p role="note" className="mb-4 text-fg-muted">
          Showing your newest {data.shownCap.toLocaleString("en-US")} memories. Search finds the rest.
        </p>
      )}
      <MemoryView memories={data.memories} profile={data.profile} now={data.now} />
    </>
  );
}

function MemorySkeleton() {
  return (
    <div className="flex flex-col gap-4" aria-busy="true" aria-label="Loading memories">
      <Skeleton className="h-11 w-56 rounded-full" />
      <Skeleton className="h-12 w-full" />
      <div className="flex gap-2">
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-9 w-20 rounded-full" />
        ))}
      </div>
      {Array.from({ length: 4 }, (_, i) => (
        <Skeleton key={i} className="h-24 w-full rounded-lg" />
      ))}
    </div>
  );
}
