import { cn } from "@/lib/cn";

/** One settings group: heading, one-line explanation, then its controls. */
export function SettingsSection({
  id,
  title,
  description,
  children,
  preview,
  className,
}: {
  id: string;
  title: string;
  description?: React.ReactNode;
  /** True while this section still shows sample data (not saved anywhere yet). */
  preview?: boolean;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className={cn("scroll-mt-24", className)}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 id={`${id}-title`} className="text-[1.4375rem] font-bold">
          {title}
        </h2>
        {preview && (
          <span className="inline-flex min-h-7 items-center rounded-full border border-dashed border-border px-2.5 text-[0.8125rem] text-fg-muted">
            Preview only
          </span>
        )}
      </div>
      {description && <p className="mt-1 max-w-[60ch] text-fg-muted">{description}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}
