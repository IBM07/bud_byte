import { getPendingApprovalCount } from "@/lib/data";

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
