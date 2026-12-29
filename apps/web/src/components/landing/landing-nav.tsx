import Link from "next/link";

import { Logo } from "@/components/shell/logo";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/cn";

import { GITHUB_URL } from "./links";

/* Fixed over the story's changing light, so each control is a solid chip of the card paper. */
const chip = "min-h-11 rounded-xl border border-paper-ink/12 bg-paper text-paper-ink shadow-md";

export function LandingNav() {
  return (
    <header className="pointer-events-none fixed inset-x-0 top-0 z-40 mx-auto flex w-full max-w-[max(72rem,80vw)] items-center justify-between gap-4 px-3 pt-3 sm:px-6 lg:px-10">
      <Link href="/" aria-label="BudByte home" className={cn(chip, "pointer-events-auto inline-flex items-center pl-2.5 pr-3.5")}>
        <Logo className="gap-2 [&_svg]:size-7 [&>span]:text-[1.1875rem]" />
      </Link>
      <nav aria-label="Site" className="pointer-events-auto flex items-center gap-2">
        <a href={GITHUB_URL} data-cta="nav-github" className={cn(buttonVariants({ variant: "ghost" }), chip, "hidden sm:inline-flex")}>
          GitHub
        </a>
        <Link href="/sign-in" data-cta="nav-try" className={cn(buttonVariants(), "rounded-xl px-5 shadow-md")}>
          Try BudByte
        </Link>
      </nav>
    </header>
  );
}
