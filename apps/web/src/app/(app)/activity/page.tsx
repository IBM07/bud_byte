import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/primitives";
import { getActivity } from "@/lib/data";

import { ActivityLog } from "./activity-log";

export const metadata: Metadata = { title: "Activity" };

export default function ActivityPage() {
  return (
    <>
      <PageHeader
        title="Activity"
        description="Everything BudByte did for you, newest first: what it remembered, every nudge, and every action on your computer. Entries can't be edited or deleted, not even by BudByte."
      />
      <Suspense fallback={<ActivitySkeleton />}>
        <ActivityContent />
      </Suspense>
    </>
  );
}

async function ActivityContent() {
  const data = await getActivity();
  return <ActivityLog entries={data.entries} timeZone={data.timezone} now={data.now} />;
}

function ActivitySkeleton() {
  return (
    <div className="flex flex-col gap-4" role="status" aria-busy="true" aria-label="Loading activity">
      <div className="flex gap-2">
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-10 w-24 rounded-full" />
        ))}
      </div>
      <Skeleton className="mt-2 h-6 w-28" />
      {Array.from({ length: 5 }, (_, i) => (
        <div key={i} className="flex items-start gap-3">
          <Skeleton className="h-4 w-16" />
          <Skeleton className="size-9 rounded-full" />
          <Skeleton className="h-12 flex-1" />
        </div>
      ))}
    </div>
  );
}
