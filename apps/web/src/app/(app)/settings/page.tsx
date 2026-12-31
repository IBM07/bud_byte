import { Check, Send } from "lucide-react";
import type { Metadata } from "next";
import { Suspense } from "react";

import { ThemeToggle } from "@/components/theme-toggle";
import { PageHeader } from "@/components/ui/page-header";
import { Card, Chip, Skeleton } from "@/components/ui/primitives";
import { getSettings } from "@/lib/data";

import { DataSection } from "./data-section";
import { DevicesSection } from "./devices-section";
import { NudgesSection } from "./nudges-section";
import { ProvidersSection } from "./providers-section";
import { SettingsSection } from "./section";
import { ScrollToSection } from "./scroll-to-section";
import { SignOutButton } from "./sign-out-button";
import { UsageSection } from "./usage-section";

export const metadata: Metadata = { title: "Settings" };

const SECTIONS = [
  { id: "account", label: "Account" },
  { id: "usage", label: "Usage" },
  { id: "providers", label: "AI providers" },
  { id: "nudges", label: "Nudges" },
  { id: "devices", label: "Devices" },
  { id: "data", label: "Your data" },
];

export default function SettingsPage() {
  return (
    <>
      <PageHeader title="Settings" />
      <nav aria-label="Settings sections" className="-mt-4 mb-10">
        <ul className="flex flex-wrap gap-x-5 gap-y-2 text-[0.9375rem]">
          {SECTIONS.map((s) => (
            <li key={s.id}>
              <a href={`#${s.id}`} className="font-medium text-primary underline-offset-4 hover:underline">
                {s.label}
              </a>
            </li>
          ))}
        </ul>
      </nav>
      <Suspense fallback={<SettingsSkeleton />}>
        <SettingsContent />
      </Suspense>
    </>
  );
}

async function SettingsContent() {
  const s = await getSettings();
  const telegram = s.me.identities.find((i) => i.kind === "telegram");
  return (
    <div className="flex flex-col gap-14">
      <SettingsSection id="account" title="Account">
        <Card className="flex flex-col divide-y divide-border p-0 sm:p-0">
          <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
            <div>
              <p className="text-[0.875rem] text-fg-muted">Name</p>
              <p className="font-medium">{s.me.display_name}</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
            <div className="flex items-center gap-3">
              <Send className="size-5 text-fg-muted" aria-hidden="true" />
              <div>
                <p className="font-medium">Telegram</p>
                <p className="text-[0.875rem] text-fg-muted">
                  {telegram ? (telegram.username ? `@${telegram.username}` : "Linked account") : "Chat, nudges and approvals on your phone"}
                </p>
              </div>
            </div>
            {telegram ? (
              <Chip tone="success">
                <Check aria-hidden="true" />
                Connected
              </Chip>
            ) : (
              <Chip>Not connected</Chip>
            )}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
            <div>
              <p className="font-medium">Appearance</p>
              <p className="text-[0.875rem] text-fg-muted">Light, dark, or follow your system</p>
            </div>
            <ThemeToggle />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
            <div>
              <p className="font-medium">Sign out</p>
              <p className="text-[0.875rem] text-fg-muted">Ends your session on this browser. Your memories stay put.</p>
            </div>
            <SignOutButton />
          </div>
        </Card>
      </SettingsSection>
      <UsageSection usage={s.usage} />
      <ProvidersSection initial={s.providers} />
      <NudgesSection initial={s.nudges} timeZone={s.me.timezone} now={s.now} />
      <DevicesSection initial={s.devices} now={s.now} />
      <DataSection />
      <ScrollToSection />
    </div>
  );
}

function SettingsSkeleton() {
  return (
    <div className="flex flex-col gap-10" aria-busy="true" aria-label="Loading settings">
      {Array.from({ length: 3 }, (_, i) => (
        <div key={i} className="flex flex-col gap-3">
          <Skeleton className="h-7 w-40" />
          <Skeleton className="h-40 w-full rounded-lg" />
        </div>
      ))}
    </div>
  );
}
