import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Logo } from "@/components/shell/logo";

import { ApiStatusCard, ApiStatusSkeleton } from "./api-status";

export const metadata: Metadata = { title: "Status" };

// Live health of the hosted API (moved here from the Phase 1 placeholder home page).
export default function StatusPage() {
  return (
    <main id="main" className="flex flex-1 flex-col items-center justify-center gap-8 px-4 py-16">
      <header className="flex flex-col items-center gap-4 text-center">
        <Link href="/" aria-label="BudByte home" className="rounded-md">
          <Logo />
        </Link>
        <h1 className="text-[2.25rem] font-bold">Service status</h1>
      </header>
      <Suspense fallback={<ApiStatusSkeleton />}>
        <ApiStatusCard />
      </Suspense>
    </main>
  );
}
