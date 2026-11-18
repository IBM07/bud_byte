import { cn } from "@/lib/cn";

/** One settings group: heading, one-line explanation, then its controls. */
export function SettingsSection({
  id,
  title,
  description,
  children,
  className,
}: {
  id: string;
  title: string;
  description?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className={cn("scroll-mt-24", className)}>
      <h2 id={`${id}-title`} className="text-[1.4375rem] font-bold">
        {title}
      </h2>
      {description && <p className="mt-1 max-w-[60ch] text-fg-muted">{description}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}
