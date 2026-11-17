import { Eye } from "lucide-react";

import { getPendingApprovalCount } from "@/lib/data";

/** Shown while the UI runs on preview data, so nobody mistakes mocks for real data. */
export function PreviewBadge() {
  return (
    <span
      className="inline-flex min-h-7 items-center gap-1.5 rounded-full border border-dashed border-border px-2.5 text-[0.8125rem] text-fg-muted"
      title="Screens show sample data until the BudByte backend is connected."
    >
      <Eye className="size-3.5" aria-hidden="true" />
      Preview data
    </span>
  );
}

/** Pending-approval count. Renders nothing when there's nothing waiting. */
export async function ApprovalsBadge() {
  const count = await getPendingApprovalCount();
  if (count === 0) return null;
  return (
    <span className="grid h-5 min-w-5 place-items-center rounded-full bg-warning px-1.5 text-[0.75rem] font-bold leading-none text-white dark:text-bg">
      {count}
      <span className="sr-only"> waiting for approval</span>
    </span>
  );
}
