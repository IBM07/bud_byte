import type { Metadata } from "next";
import { Suspense } from "react";

import { Skeleton } from "@/components/ui/primitives";
import { getNudgePrefs, requireMe } from "@/lib/data";

import { Onboarding } from "./onboarding";

export const metadata: Metadata = { title: "Set up BudByte" };

export default function OnboardingPage() {
  return (
    <div className="w-full max-w-xl">
      <Suspense fallback={<OnboardingSkeleton />}>
        <OnboardingContent />
      </Suspense>
    </div>
  );
}

async function OnboardingContent() {
  const me = await requireMe();
  const nudges = await getNudgePrefs();
  const tg = me.identities.find((i) => i.kind === "telegram");
  return (
    <Onboarding
      nudges={nudges}
      telegram={{
        linked: tg !== undefined,
        username: tg?.username || null,
        bot: process.env.NEXT_PUBLIC_TELEGRAM_BOT_USERNAME?.replace(/^@/, "") || null,
      }}
    />
  );
}

function OnboardingSkeleton() {
  return (
    <div className="flex flex-col gap-4" aria-busy="true" aria-label="Loading set-up">
      <Skeleton className="h-6 w-1/2" />
      <Skeleton className="h-64 w-full rounded-lg" />
    </div>
  );
}
