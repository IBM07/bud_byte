import "@/lib/app-fonts";

import Link from "next/link";

import { Logo } from "@/components/shell/logo";
import { ThemeToggle } from "@/components/theme-toggle";

export default function AuthLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only focus-visible:not-sr-only focus-visible:fixed focus-visible:left-4 focus-visible:top-4 focus-visible:z-50 focus-visible:rounded-md focus-visible:bg-primary focus-visible:px-4 focus-visible:py-2 focus-visible:font-medium focus-visible:text-on-primary"
      >
        Skip to content
      </a>
      <header className="flex items-center justify-between px-4 py-4 sm:px-8">
        <Link href="/" aria-label="BudByte home" className="rounded-md outline-offset-4">
          <Logo />
        </Link>
        <ThemeToggle />
      </header>
      <main id="main" tabIndex={-1} className="flex flex-1 justify-center px-4 pb-16 pt-6 outline-none sm:items-center sm:px-8">
        {children}
      </main>
    </div>
  );
}
