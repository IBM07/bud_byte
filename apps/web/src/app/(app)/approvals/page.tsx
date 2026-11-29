import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/primitives";
import { getApprovals } from "@/lib/data";

import { ApprovalList } from "./approval-list";

export const metadata: Metadata = { title: "Approvals" };

export default function ApprovalsPage() {
  return (
    <>
      <PageHeader
        title="Approvals"
        description="BudByte asks before it does anything on your computer. Nothing happens until you approve, and unanswered requests expire after 15 minutes."
      />
      <Suspense fallback={<ApprovalsSkeleton />}>
        <ApprovalsContent />
      </Suspense>
    </>
  );
}

async function ApprovalsContent() {
  const data = await getApprovals();
  return <ApprovalList initial={data.approvals} now={data.now} />;
}

function ApprovalsSkeleton() {
  return (
    <div className="flex flex-col gap-4" role="status" aria-busy="true" aria-label="Loading approvals">
      <Skeleton className="h-7 w-48" />
      <Skeleton className="h-72 w-full rounded-lg" />
      <Skeleton className="h-72 w-full rounded-lg" />
    </div>
  );
}
