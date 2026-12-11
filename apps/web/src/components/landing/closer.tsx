import Link from "next/link";

import { LogoMark } from "@/components/shell/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/cn";

import { GITHUB_URL } from "./links";
import { MarkOnView } from "./mark-on-view";
import { Station, stationScroll } from "./station";
import { card, tilt } from "./story/story";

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
    <Station id="closer" height={100} aria-labelledby="closer-title">
      <div data-paper="" data-tall="" className={cn(card, stationScroll)} style={tilt(10)}>
        <div className="md:grid md:grid-cols-[minmax(0,6fr)_minmax(0,5fr)] md:items-center md:gap-x-10 side:block">
          <h2
            id="closer-title"
            className="station-rise text-[clamp(1.375rem,3svh+0.375rem,2.5rem)] font-bold leading-[1.04] tracking-[-0.02em] [font-variation-settings:'opsz'_96,'wdth'_88]"
          >
            Give BudByte the next thing <MarkOnView>you&rsquo;d forget.</MarkOnView>
          </h2>
          <div className="mt-3 flex flex-wrap items-center gap-2 md:mt-0 md:justify-end side:mt-3 side:justify-start">
            <Link href="/sign-in" data-cta="closer-primary" className={cn(buttonVariants({ size: "lg" }), "min-h-11 px-6")}>
              Try the preview
            </Link>
            <a href={GITHUB_URL} data-cta="closer-github" className={cn(buttonVariants({ variant: "secondary", size: "lg" }), "min-h-11")}>
              Read the code
            </a>
          </div>
        </div>
        <dl className="mt-3 grid gap-1 border-t border-paper-ink/20 pt-2 md:grid-cols-3 md:gap-6 md:pt-3 side:grid-cols-1 side:gap-1">
          {FACTS.map((f) => (
            <div key={f.term} className="max-md:text-[0.8125rem] max-md:leading-snug side:text-[0.75rem]">
              <dt className="inline font-display font-bold md:block md:text-[1rem]">{f.term}</dt>{" "}
              <dd className="inline text-paper-muted md:block md:text-[0.875rem] md:leading-snug">{f.detail}</dd>
            </div>
          ))}
        </dl>
      </div>
    </Station>
  );
}

export function Footer() {
  const link = "rounded-sm text-fg-muted underline-offset-4 transition-colors hover:text-fg hover:underline";
  return (
    <footer className="relative z-10">
      {/* The 3D world melts into the page: a tall fade from clear to the page colour. */}
      <div
        aria-hidden="true"
        className="pointer-events-none h-40"
        style={{ backgroundImage: "linear-gradient(to bottom, transparent, var(--bg))" }}
      />
      <div className="bg-bg">
        <div className="mx-auto max-w-6xl px-5 pb-8 sm:px-8 lg:px-12">
          <p
            aria-hidden="true"
            className="whitespace-nowrap text-center font-display text-[clamp(3.5rem,11vw,10.5rem)] font-bold leading-[0.95] tracking-[-0.03em] text-fg [font-variation-settings:'opsz'_96,'wdth'_82]"
          >
            Bud<MarkOnView delay={0.1}>Byte</MarkOnView>
          </p>
          <div className="mt-6 flex justify-center">
            <Link href="/sign-in" data-cta="footer-primary" className={cn(buttonVariants({ size: "lg" }), "min-h-11 px-6")}>
              Try the preview
            </Link>
          </div>
          <div className="mt-12 flex flex-wrap items-center justify-between gap-6 border-t border-border pt-6">
            <div className="flex items-center gap-3 text-[0.9375rem] text-fg-muted">
              <LogoMark className="size-6" />
              <span>Built in public by one developer.</span>
            </div>
            <nav aria-label="Footer" className="flex flex-wrap items-center gap-x-5 gap-y-2 text-[0.9375rem]">
              <a href={GITHUB_URL} className={link}>
                GitHub
              </a>
              <Link href="/status" className={link}>
                Status
              </Link>
              <ThemeToggle />
            </nav>
          </div>
        </div>
      </div>
    </footer>
  );
}
