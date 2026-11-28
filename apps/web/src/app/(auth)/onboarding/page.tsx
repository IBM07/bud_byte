import type { Metadata } from "next";

import { Onboarding } from "./onboarding";

export const metadata: Metadata = { title: "Set up BudByte" };

export default function OnboardingPage() {
  return (
    <div className="w-full max-w-xl">
      <Onboarding />
    </div>
  );
}
