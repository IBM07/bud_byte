import { ShieldCheck } from "lucide-react";
import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { getApprovals } from "@/lib/data";

import { ApprovalList } from "./approval-list";

export const metadata: Metadata = { title: "Approvals" };

export default function ApprovalsPage() {
  return (
    <>
      <PageHeader
        title="Approvals"
        description="BudByte asks here and on Telegram before it acts on your PC. Answer in either place."
      />
      <Suspense fallback={<ApprovalsSkeleton />}>
        <ApprovalsContent />
      </Suspense>
    </>
  );
}

async function ApprovalsContent() {
  const data = await getApprovals();
  if (!data.approvals) {
    return (
      <EmptyState icon={ShieldCheck} title="Controlling a PC isn't open for your account yet">
        When it is, everything BudByte wants to do on your PC waits here for your OK.
      </EmptyState>
    );
  }
  return <ApprovalList initial={data.approvals} now={data.now} />;
}

function ApprovalsSkeleton() {
  return (
    <div className="flex flex-col gap-4" aria-busy="true" aria-label="Loading approvals">
      <Skeleton className="h-7 w-48" />
      <Skeleton className="h-72 w-full rounded-lg" />
      <Skeleton className="h-72 w-full rounded-lg" />
    </div>
  );
}
