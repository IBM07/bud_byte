import { cn } from "@/lib/cn";

/** Empty screen or section: an invitation to act, not a mood. */
export function EmptyState({
  icon: Icon,
  title,
  children,
  action,
  className,
}: {
  icon: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  title: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-start gap-3 rounded-lg border border-dashed border-border p-6", className)}>
      <Icon className="size-6 text-fg-muted" aria-hidden />
      <div>
        <p className="font-semibold">{title}</p>
        {children && <p className="mt-1 max-w-[52ch] text-fg-muted">{children}</p>}
      </div>
      {action}
    </div>
  );
}
