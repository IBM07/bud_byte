import { cn } from "@/lib/cn";

/** BudByte mark: a pine speech bubble with a highlighter stroke through it. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={cn("size-8", className)}>
      <path
        d="M6 4h20a4 4 0 0 1 4 4v13a4 4 0 0 1-4 4H14l-6.2 4.6A1 1 0 0 1 6.2 28.8V25H6a4 4 0 0 1-4-4V8a4 4 0 0 1 4-4Z"
        className="fill-primary"
      />
      <path d="M8 15.5h16" strokeWidth="5" strokeLinecap="round" className="stroke-highlight" />
      <path d="M9 15.5h9" strokeWidth="2" strokeLinecap="round" className="stroke-on-primary opacity-90" />
    </svg>
  );
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark />
      <span className="font-display text-[1.3125rem] font-bold tracking-tight [font-variation-settings:'opsz'_96,'wdth'_88]">
        BudByte
      </span>
    </span>
  );
}
