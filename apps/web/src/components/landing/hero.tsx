import { Star } from "lucide-react";
import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { Highlight } from "@/components/ui/highlight";
import { cn } from "@/lib/cn";

import { HeroField } from "./hero-field";
import { LandingNav } from "./landing-nav";
import { GITHUB_URL } from "./links";

/**
 * First viewport: the day's scraps (3D on capable screens, HTML otherwise) with the one
 * promise BudByte catches. The headline and actions are plain server HTML, so they are
 * the LCP and never wait on the scene.
 */
export function Hero() {
  return (
    <section aria-labelledby="hero-title" className="relative flex min-h-[100svh] flex-col">
      <HeroField className="relative h-[38svh] min-h-[17rem] md:h-[42svh] lg:absolute lg:inset-0 lg:h-auto" />
      <div className="absolute inset-x-0 top-0 lg:static">
        <LandingNav />
      </div>

      <div className="relative z-10 mx-auto flex w-full max-w-6xl flex-1 flex-col justify-center px-5 pb-16 sm:px-8 md:pb-20 lg:px-12 lg:pb-24">
        <h1
          id="hero-title"
          className="max-w-[11ch] text-[3.25rem] font-bold leading-[0.98] tracking-[-0.02em] [font-variation-settings:'opsz'_96,'wdth'_88] sm:text-[4.5rem] lg:text-[6rem]"
        >
          You said you&rsquo;d <Highlight delay={0.45}>call Sam</Highlight>.
        </h1>
        <p className="mt-6 max-w-[34rem] text-[1.1875rem] text-fg-muted sm:text-[1.3125rem]">
          BudByte remembers what you say in passing, nudges you when it&rsquo;s time, and helps get it done. Even from
          your phone, away from your desk.
        </p>
        <div className="mt-9 flex flex-wrap items-center gap-3">
          <Link href="/sign-in" className={cn(buttonVariants({ size: "lg" }), "min-h-13 px-7")}>
            Try the preview
          </Link>
          <a href={GITHUB_URL} className={buttonVariants({ variant: "ghost", size: "lg" })}>
            <Star aria-hidden="true" />
            Star on GitHub
          </a>
        </div>
        <p className="mt-4 text-[0.9375rem] text-fg-muted">Free. No card. Open source.</p>
      </div>
    </section>
  );
}
