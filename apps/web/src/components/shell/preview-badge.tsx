"use client";

import { Eye } from "lucide-react";
import { usePathname } from "next/navigation";

import { isPreviewRoute } from "@/lib/preview";

/** Shown only on screens that still run on preview data, so nobody mistakes mocks for real data. */
export function PreviewBadge() {
  const pathname = usePathname();
  if (!isPreviewRoute(pathname)) return null;
  return (
    <span
      className="inline-flex min-h-7 items-center gap-1.5 rounded-full border border-dashed border-border px-2.5 text-[0.8125rem] text-fg-muted"
      title="This screen shows sample data until its part of the BudByte backend is connected."
    >
      <Eye className="size-3.5" aria-hidden="true" />
      Preview data
    </span>
  );
}
