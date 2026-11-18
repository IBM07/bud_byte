"use client";

import { Minus, Plus } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/cn";
import { actions } from "@/lib/data/actions";
import type { Channel, NudgePrefs } from "@/lib/data/types";
import { spring } from "@/lib/motion";

import { SettingsSection } from "./section";

const TONES: { value: NudgePrefs["tone"]; label: string; sample: string }[] = [
  { value: "gentle", label: "Gentle", sample: "Whenever you're ready: call Sam about the weekend." },
  { value: "direct", label: "Direct", sample: "Call Sam about the weekend. Due at 6 pm." },
  { value: "playful", label: "Playful", sample: "Sam's weekend plans won't make themselves. Quick call?" },
];

const CHANNELS: { value: Channel; label: string }[] = [
  { value: "telegram", label: "Telegram" },
  { value: "desktop", label: "Desktop app" },
  { value: "web", label: "Web app" },
];

const radioCard =
  "flex cursor-pointer gap-3 rounded-md border border-border bg-surface p-3.5 transition-colors duration-(--duration-fast) hover:bg-surface-2 has-[:checked]:border-primary has-[:checked]:bg-primary-soft has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-primary";

export function NudgesSection({ initial }: { initial: NudgePrefs }) {
  const [saved, setSaved] = useState(initial);
  const [prefs, setPrefs] = useState(initial);
  const [saving, setSaving] = useState(false);
  const toast = useToast();
  const id = useId();
  const dirty = JSON.stringify(prefs) !== JSON.stringify(saved);

  const set = <K extends keyof NudgePrefs>(key: K, value: NudgePrefs[K]) => setPrefs((p) => ({ ...p, [key]: value }));

  const save = async () => {
    setSaving(true);
    const res = await actions.saveNudgePrefs(prefs);
    setSaving(false);
    if (!res.ok) {
      toast({ title: "Couldn't save nudge settings", description: "Check your connection and try again.", tone: "danger" });
      return;
    }
    setSaved(prefs);
    toast({ title: "Nudge settings saved" });
  };

  return (
    <SettingsSection
      id="nudges"
      title="Nudges"
      description="How and when BudByte reminds you. It also learns which timing works for you and adjusts within these limits."
    >
      <Card className="flex flex-col gap-7">
        <fieldset>
          <legend className="font-semibold">Tone</legend>
          <div className="mt-2 grid gap-2 sm:grid-cols-3">
            {TONES.map((t) => (
              <label key={t.value} className={cn(radioCard, "flex-col")}>
                <span className="flex items-center gap-2 font-medium">
                  <input
                    type="radio"
                    name={`${id}-tone`}
                    value={t.value}
                    checked={prefs.tone === t.value}
                    onChange={() => set("tone", t.value)}
                    className="size-4 accent-(--primary)"
                  />
                  {t.label}
                </span>
                <span className="text-[0.9375rem] text-fg-muted">&ldquo;{t.sample}&rdquo;</span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend className="font-semibold">Quiet hours</legend>
          <p className="text-[0.9375rem] text-fg-muted">No nudges between these times. Urgent approvals still come through.</p>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2">
              <span>From</span>
              <input
                type="time"
                value={prefs.quietHours.start}
                onChange={(e) => set("quietHours", { ...prefs.quietHours, start: e.target.value })}
                className="min-h-11 rounded-md border border-border bg-bg px-3 tabular-nums outline-none focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-primary/25"
              />
            </label>
            <label className="flex items-center gap-2">
              <span>to</span>
              <input
                type="time"
                value={prefs.quietHours.end}
                onChange={(e) => set("quietHours", { ...prefs.quietHours, end: e.target.value })}
                className="min-h-11 rounded-md border border-border bg-bg px-3 tabular-nums outline-none focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-primary/25"
              />
            </label>
          </div>
        </fieldset>

        <fieldset>
          <legend className="font-semibold">Where to nudge you</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {CHANNELS.map((c) => (
              <label key={c.value} className={cn(radioCard, "items-center py-2.5")}>
                <input
                  type="radio"
                  name={`${id}-channel`}
                  value={c.value}
                  checked={prefs.channel === c.value}
                  onChange={() => set("channel", c.value)}
                  className="size-4 accent-(--primary)"
                />
                {c.label}
              </label>
            ))}
          </div>
        </fieldset>

        <div>
          <p id={`${id}-max`} className="font-semibold">
            Most nudges in a day
          </p>
          <div className="mt-2 flex items-center gap-3" role="group" aria-labelledby={`${id}-max`}>
            <Button
              variant="secondary"
              size="icon"
              aria-label="Fewer nudges"
              disabled={prefs.maxPerDay <= 1}
              onClick={() => set("maxPerDay", prefs.maxPerDay - 1)}
            >
              <Minus aria-hidden="true" />
            </Button>
            <output aria-live="polite" className="min-w-10 text-center text-[1.3125rem] font-semibold tabular-nums">
              {prefs.maxPerDay}
            </output>
            <Button
              variant="secondary"
              size="icon"
              aria-label="More nudges"
              disabled={prefs.maxPerDay >= 20}
              onClick={() => set("maxPerDay", prefs.maxPerDay + 1)}
            >
              <Plus aria-hidden="true" />
            </Button>
          </div>
        </div>

        <AnimatePresence initial={false}>
          {dirty && (
            <motion.div
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 6 }}
              transition={spring.snappy}
              className="flex flex-wrap items-center gap-2 border-t border-border pt-5"
            >
              <p className="mr-auto text-[0.9375rem] text-fg-muted">You have unsaved changes.</p>
              <Button variant="ghost" onClick={() => setPrefs(saved)}>
                Discard
              </Button>
              <Button onClick={() => void save()} disabled={saving}>
                {saving ? "Saving…" : "Save nudge settings"}
              </Button>
            </motion.div>
          )}
        </AnimatePresence>
      </Card>
    </SettingsSection>
  );
}
