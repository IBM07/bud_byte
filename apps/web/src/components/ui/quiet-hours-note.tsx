import { TriangleAlert } from "lucide-react";

import { describeQuietHours } from "@/lib/quiet-hours";

/** The chosen quiet hours in words, so a mix-up of am and pm is easy to spot. */
export function QuietHoursNote({ start, end }: { start: string; end: string }) {
  const quiet = describeQuietHours(start, end);
  return (
    <div aria-live="polite" className="mt-3 text-[0.9375rem]">
      {quiet && <p className="text-fg-muted">{quiet.text}</p>}
      {quiet?.long && (
        <p className="mt-2 flex items-start gap-2 rounded-md bg-warning-soft px-3 py-2 text-fg">
          <TriangleAlert className="mt-1 size-4 shrink-0 text-warning" aria-hidden="true" />
          That&apos;s most of the day, so many reminders will come late. Did you mix up am and pm?
        </p>
      )}
    </div>
  );
}
