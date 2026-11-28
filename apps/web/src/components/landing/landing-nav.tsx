import Link from "next/link";

import { Logo } from "@/components/shell/logo";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/cn";

import { GITHUB_URL } from "./links";

export function LandingNav() {
  return (
    <header className="relative z-20 mx-auto flex w-full max-w-6xl items-center justify-between gap-4 px-5 pt-5 sm:px-8 lg:px-12">
      <Link href="/" aria-label="BudByte home" className="rounded-md">
        <Logo />
      </Link>
      <nav aria-label="Site" className="flex items-center gap-1 sm:gap-2">
        <a href={GITHUB_URL} className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "hidden sm:inline-flex")}>
          GitHub
        </a>
        <Link href="/sign-in" className={buttonVariants({ variant: "secondary", size: "sm" })}>
          Try it
        </Link>
      </nav>
    </header>
  );
}
