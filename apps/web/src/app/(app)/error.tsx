"use client";

import { RefreshCw, TriangleAlert } from "lucide-react";

import { Button } from "@/components/ui/button";

/** Error state for any app screen: say what happened and what to do next. */
export default function AppError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-start gap-4 rounded-lg border border-danger/30 bg-danger-soft p-6">
      <TriangleAlert className="size-6 text-danger" aria-hidden="true" />
      <div>
        <h1 className="text-[1.75rem] font-bold">This screen didn&apos;t load</h1>
        <p className="mt-1 max-w-[52ch] text-fg-muted">
          BudByte couldn&apos;t reach its server. Your data is safe. Try again in a moment.
        </p>
      </div>
      <Button onClick={reset} variant="secondary">
        <RefreshCw aria-hidden="true" />
        Try again
      </Button>
    </div>
  );
}
