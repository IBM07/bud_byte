import Link from "next/link";

import { LogoMark } from "@/components/shell/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/cn";

import { GITHUB_URL } from "./links";
import { MarkOnView } from "./mark-on-view";

const FACTS = [
  { term: "Free", detail: "No card, no trial clock. It runs on free tiers." },
  { term: "Open source", detail: "MIT licensed. Read every line on GitHub." },
  {
    term: "Your data",
    detail: "Stored on BudByte's servers so it can remember for you. Export or delete it any time in Settings.",
  },
];

export function Closer() {
  return (
    <section aria-labelledby="closer" className="mx-auto max-w-6xl px-5 py-24 sm:px-8 md:py-36 lg:px-12">
      <h2
        id="closer"
        className="max-w-[14ch] text-[2.75rem] font-bold leading-[1] tracking-[-0.02em] [font-variation-settings:'opsz'_96,'wdth'_88] sm:text-[4rem] lg:text-[5rem]"
      >
        Put it down. <MarkOnView>BudByte&rsquo;s got it.</MarkOnView>
      </h2>
      <div className="mt-10 flex flex-wrap items-center gap-3">
        <Link href="/sign-in" className={cn(buttonVariants({ size: "lg" }), "min-h-13 px-7")}>
          Try the preview
        </Link>
        <a href={GITHUB_URL} className={buttonVariants({ variant: "secondary", size: "lg" })}>
          Read the code
        </a>
      </div>
      <dl className="mt-16 grid gap-8 border-t border-border pt-10 sm:grid-cols-3">
        {FACTS.map((f) => (
          <div key={f.term}>
            <dt className="font-display text-[1.1875rem] font-bold">{f.term}</dt>
            <dd className="mt-1 text-fg-muted">{f.detail}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function Footer() {
  return (
    <footer className="border-t border-border">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-6 px-5 py-8 sm:px-8 lg:px-12">
        <div className="flex items-center gap-3 text-[0.9375rem] text-fg-muted">
          <LogoMark className="size-6" />
          <span>Built in public by one developer.</span>
        </div>
        <nav aria-label="Footer" className="flex flex-wrap items-center gap-x-5 gap-y-2 text-[0.9375rem]">
          <a href={GITHUB_URL} className="rounded-sm text-fg-muted underline-offset-4 hover:text-fg hover:underline">
            GitHub
          </a>
          <Link href="/status" className="rounded-sm text-fg-muted underline-offset-4 hover:text-fg hover:underline">
            Status
          </Link>
          <ThemeToggle />
        </nav>
      </div>
    </footer>
  );
}
