"use client";

import { Ellipsis } from "lucide-react";
import { motion } from "motion/react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Dialog } from "radix-ui";

import { ThemeToggle } from "@/components/theme-toggle";
import { cn } from "@/lib/cn";
import { spring } from "@/lib/motion";

import { LogoMark, Logo } from "./logo";
import { NAV_ITEMS } from "./nav-items";

const isActive = (pathname: string, href: string) => pathname === href || pathname.startsWith(`${href}/`);

/** Desktop / tablet: a left rail with labels. */
export function SideNav({ approvalsBadge, footer }: { approvalsBadge: React.ReactNode; footer: React.ReactNode }) {
  const pathname = usePathname();
  return (
    <nav aria-label="Main" className="flex h-full flex-col gap-6 px-4 py-6">
      <Link href="/today" className="rounded-md px-2 py-1" aria-label="BudByte, go to Today">
        <Logo />
      </Link>
      <ul className="flex flex-col gap-1">
        {NAV_ITEMS.map(({ href, label, Icon }) => {
          const active = isActive(pathname, href);
          return (
            <li key={href}>
              <Link
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative flex min-h-11 items-center gap-3 rounded-md px-3 text-fg-muted transition-colors duration-(--duration-fast) hover:text-fg",
                  active && "text-fg",
                )}
              >
                {active && (
                  <motion.span
                    layoutId="side-nav-active"
                    className="absolute inset-0 rounded-md bg-surface shadow-sm"
                    transition={spring.snappy}
                  />
                )}
                <Icon className="relative size-5" aria-hidden="true" />
                <span className="relative font-medium">{label}</span>
                {href === "/approvals" && <span className="relative ml-auto">{approvalsBadge}</span>}
              </Link>
            </li>
          );
        })}
      </ul>
      <div className="mt-auto flex flex-col gap-4 px-1">{footer}</div>
    </nav>
  );
}

/** Mobile: a bottom tab bar with four destinations plus "More". */
export function BottomNav({ approvalsBadge }: { approvalsBadge: React.ReactNode }) {
  const pathname = usePathname();
  const moreItems = NAV_ITEMS.filter((i) => !i.mobile);
  const moreActive = moreItems.some((i) => isActive(pathname, i.href));

  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
    >
      <ul className="mx-auto grid max-w-lg grid-cols-5">
        {NAV_ITEMS.filter((i) => i.mobile).map(({ href, label, Icon }) => {
          const active = isActive(pathname, href);
          return (
            <li key={href}>
              <Link
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative flex min-h-16 flex-col items-center justify-center gap-1 text-[0.75rem] font-medium text-fg-muted",
                  active && "text-primary",
                )}
              >
                {active && (
                  <motion.span
                    layoutId="bottom-nav-active"
                    className="absolute top-0 h-0.5 w-8 rounded-full bg-primary"
                    transition={spring.snappy}
                  />
                )}
                <Icon className="size-5" aria-hidden="true" />
                {label}
              </Link>
            </li>
          );
        })}
        <li>
          <Dialog.Root>
            <Dialog.Trigger
              className={cn(
                "relative flex min-h-16 w-full cursor-pointer flex-col items-center justify-center gap-1 text-[0.75rem] font-medium text-fg-muted",
                moreActive && "text-primary",
              )}
            >
              <span className="relative">
                <Ellipsis className="size-5" aria-hidden="true" />
                <span className="absolute -right-3 -top-2">{approvalsBadge}</span>
              </span>
              More
            </Dialog.Trigger>
            <Dialog.Portal>
              <Dialog.Overlay className="sheet-overlay fixed inset-0 z-50 bg-(--scrim)" />
              <Dialog.Content className="sheet-content fixed inset-x-0 bottom-0 z-50 rounded-t-xl border-t border-border bg-surface px-4 pb-[calc(env(safe-area-inset-bottom)+1.5rem)] pt-3 shadow-lg">
                <div className="mx-auto mb-4 h-1 w-10 rounded-full bg-border" aria-hidden="true" />
                <Dialog.Title className="sr-only">More</Dialog.Title>
                <Dialog.Description className="sr-only">Approvals, activity, settings and theme</Dialog.Description>
                <ul className="flex flex-col gap-1">
                  {moreItems.map(({ href, label, Icon }) => (
                    <li key={href}>
                      <Dialog.Close asChild>
                        <Link
                          href={href}
                          aria-current={isActive(pathname, href) ? "page" : undefined}
                          className="flex min-h-12 items-center gap-3 rounded-md px-3 font-medium hover:bg-surface-2 aria-[current=page]:text-primary"
                        >
                          <Icon className="size-5" aria-hidden="true" />
                          {label}
                          {href === "/approvals" && <span className="ml-auto">{approvalsBadge}</span>}
                        </Link>
                      </Dialog.Close>
                    </li>
                  ))}
                </ul>
                <div className="mt-4 flex items-center justify-between border-t border-border px-3 pt-4">
                  <span className="text-fg-muted">Theme</span>
                  <ThemeToggle />
                </div>
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
        </li>
      </ul>
    </nav>
  );
}

/** Mobile top bar: logo only. Keeps the content area calm. */
export function MobileHeader({ badge }: { badge: React.ReactNode }) {
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-border bg-bg/90 px-4 backdrop-blur md:hidden">
      <Link href="/today" aria-label="BudByte, go to Today" className="inline-flex items-center gap-2 rounded-md">
        <LogoMark className="size-7" />
        <span className="font-display text-lg font-bold">BudByte</span>
      </Link>
      {badge}
    </header>
  );
}
