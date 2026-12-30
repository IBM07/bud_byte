"use client";

import { motion } from "motion/react";
import { Tabs } from "radix-ui";
import { useState } from "react";

import type { Memory, Profile } from "@/lib/data/types";
import { spring } from "@/lib/motion";
import { useFocusRefresh } from "@/lib/use-fresh";

import { MemoryList } from "./memory-list";
import { ProfilePanel } from "./profile-panel";

type Tab = "memories" | "profile";

/** Two views of what BudByte knows: individual memories, and the profile summary. */
export function MemoryView({ memories, profile, now }: { memories: Memory[]; profile: Profile; now: number }) {
  const [tab, setTab] = useState<Tab>("memories");
  const [hasProposal, setHasProposal] = useState(profile.proposal !== null);
  useFocusRefresh();

  const tabs: { value: Tab; label: string; badge?: string }[] = [
    { value: "memories", label: "Memories" },
    { value: "profile", label: "Profile", badge: hasProposal ? "1 suggestion" : undefined },
  ];

  return (
    <Tabs.Root value={tab} onValueChange={(v) => setTab(v as Tab)}>
      <Tabs.List
        aria-label="Memory views"
        className="mb-6 inline-flex rounded-full border border-border bg-surface-2 p-1"
      >
        {tabs.map((t) => (
          <Tabs.Trigger
            key={t.value}
            value={t.value}
            className="relative flex min-h-10 cursor-pointer items-center gap-2 rounded-full px-4 font-medium text-fg-muted transition-colors duration-(--duration-fast) hover:text-fg data-[state=active]:text-fg"
          >
            {tab === t.value && (
              <motion.span
                layoutId="memory-tab-pill"
                className="absolute inset-0 rounded-full bg-surface shadow-sm"
                transition={spring.snappy}
              />
            )}
            <span className="relative">{t.label}</span>
            {t.badge && (
              <span className="relative rounded-full bg-highlight px-2 py-0.5 text-[0.75rem] font-semibold text-fg">
                {t.badge}
              </span>
            )}
          </Tabs.Trigger>
        ))}
      </Tabs.List>

      {/* forceMount keeps each panel's state (search, drafts) when switching tabs. */}
      <Tabs.Content value="memories" forceMount className="outline-none data-[state=inactive]:hidden">
        <MemoryList initial={memories} now={now} />
      </Tabs.Content>
      <Tabs.Content value="profile" forceMount className="outline-none data-[state=inactive]:hidden">
        <ProfilePanel initial={profile} now={now} onProposalChange={setHasProposal} />
      </Tabs.Content>
    </Tabs.Root>
  );
}
