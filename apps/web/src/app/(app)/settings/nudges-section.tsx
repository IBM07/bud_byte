"use client";

import { Minus, Pause, Play, Plus } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";
import { QuietHoursNote } from "@/components/ui/quiet-hours-note";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/cn";
import { actions } from "@/lib/data/actions";
import { applyEdits } from "@/lib/data/map";
import type { NudgePrefs } from "@/lib/data/types";
import { formatDay, formatTime } from "@/lib/format";
import { CHANNELS, radioCard, TONES } from "@/lib/nudge-options";
import { spring } from "@/lib/motion";
import { useFresh } from "@/lib/use-fresh";
import { addDays, dayOf, momentOf } from "@/lib/zoned";

import { SettingsSection } from "./section";

export function NudgesSection({ initial, timeZone, now }: { initial: NudgePrefs; timeZone: string; now: number }) {
  const [saved, setSaved] = useState(initial);
  const [prefs, setPrefs] = useState(initial);
  const [saving, setSaving] = useState(false);
  const toast = useToast();
  const id = useId();
  const dirty = JSON.stringify(prefs) !== JSON.stringify(saved);

  // Changed elsewhere, such as a pause on Telegram. Unsaved edits wait their turn.
  const skipWaiting = useFresh(
    initial,
    (fresh) => {
      setSaved(fresh);
      setPrefs(fresh);
    },
    dirty || saving,
  );

  const set = <K extends keyof NudgePrefs>(key: K, value: NudgePrefs[K]) => setPrefs((p) => ({ ...p, [key]: value }));

  const complete = [prefs.quietHours.start, prefs.quietHours.end, prefs.checkin.time].every(Boolean);

  const store = async (next: NudgePrefs, title: string) => {
    setSaving(true);
    const res = await actions.saveNudgePrefs(saved, next);
    setSaving(false);
    if (res.ok) {
      skipWaiting();
      // Show what was changed elsewhere too, and keep edits that weren't part of this save.
      setPrefs((p) => applyEdits(next, p, res.prefs));
      setSaved(res.prefs);
      toast({ title });
    } else toast({ title: "Couldn't save nudge settings", description: res.error, tone: "danger" });
    return res.ok;
  };

  // Pausing takes effect at once and leaves unsaved edits alone.
  const paused = saved.pausedUntil !== null && Date.parse(saved.pausedUntil) > now;
  const setPause = async (pausedUntil: string | null) => {
    await store({ ...saved, pausedUntil }, pausedUntil ? "Nudges paused until tomorrow" : "Nudges are back on");
  };
  const tomorrow = () => new Date(momentOf(addDays(dayOf(Date.now(), timeZone), 1), "00:00", timeZone)).toISOString();

  return (
    <SettingsSection
      id="nudges"
      title="Nudges"
      description="How and when BudByte reminds you about your to-dos."
    >
      <Card className="flex flex-col gap-7">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-semibold">{paused ? "Nudges are paused" : "Nudges are on"}</p>
            <p className="text-[0.9375rem] text-fg-muted">
              {paused && saved.pausedUntil
                ? `They start again ${formatDay(saved.pausedUntil, timeZone, now).replace(/^To/, "to")}, ${formatTime(saved.pausedUntil, timeZone)}.`
                : "Need a quiet day? Pause them and they come back tomorrow."}
            </p>
          </div>
          <Button variant="secondary" disabled={saving} onClick={() => void setPause(paused ? null : tomorrow())}>
            {paused ? <Play aria-hidden="true" /> : <Pause aria-hidden="true" />}
            {paused ? "Resume nudges" : "Pause until tomorrow"}
          </Button>
        </div>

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
          <p className="text-[0.9375rem] text-fg-muted">Nudges wait until these hours are over. Set both to the same time for none.</p>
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
          <QuietHoursNote start={prefs.quietHours.start} end={prefs.quietHours.end} />
        </fieldset>

        <fieldset>
          <legend className="font-semibold">Morning check-in</legend>
          <p className="text-[0.9375rem] text-fg-muted">One message with what&apos;s due today. Nothing due, no message.</p>
          <div className="mt-2 flex flex-wrap items-center gap-x-6 gap-y-3">
            <label className="flex min-h-11 cursor-pointer items-center gap-2.5">
              <input
                type="checkbox"
                checked={prefs.checkin.enabled}
                onChange={(e) => set("checkin", { ...prefs.checkin, enabled: e.target.checked })}
                className="size-4 accent-(--primary)"
              />
              Send me a check-in
            </label>
            {prefs.checkin.enabled && (
              <label className="flex items-center gap-2">
                <span>at</span>
                <input
                  type="time"
                  aria-label="Check-in time"
                  value={prefs.checkin.time}
                  onChange={(e) => set("checkin", { ...prefs.checkin, time: e.target.value })}
                  className="min-h-11 rounded-md border border-border bg-bg px-3 tabular-nums outline-none focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-primary/25"
                />
              </label>
            )}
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
              <p className="mr-auto text-[0.9375rem] text-fg-muted">{complete ? "You have unsaved changes." : "Fill in every time to save."}</p>
              <Button variant="ghost" onClick={() => setPrefs(saved)}>
                Discard
              </Button>
              <Button onClick={() => void store(prefs, "Nudge settings saved")} disabled={saving || !complete}>
                {saving ? "Saving…" : "Save nudge settings"}
              </Button>
            </motion.div>
          )}
        </AnimatePresence>
      </Card>
    </SettingsSection>
  );
}
