"use client";

import { Laptop, Monitor, Pause, Play, Plus, Trash2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/cn";
import { actions } from "@/lib/data/actions";
import type { Device } from "@/lib/data/types";
import { formatRelative } from "@/lib/format";
import { duration, spring } from "@/lib/motion";
import { useFocusRefresh, useFresh } from "@/lib/use-fresh";

import { PairDialog } from "./pair-dialog";
import { SettingsSection } from "./section";

const STATUS: Record<Device["status"], { label: string; dot: string }> = {
  online: { label: "Online", dot: "bg-success" },
  offline: { label: "Offline", dot: "bg-fg-muted" },
  paused: { label: "Paused: BudByte won't act on it", dot: "bg-warning" },
};

const ABOUT = "PCs BudByte can act on. Pausing one stops everything on it straight away. Which folders, apps and sites it may open is set on the PC itself.";

/** `initial` is null when this account can't control a PC. */
export function DevicesSection({ initial, now }: { initial: Device[] | null; now: number }) {
  if (initial) return <Devices initial={initial} now={now} />;
  return (
    <SettingsSection id="devices" title="Devices" description={ABOUT}>
      <EmptyState icon={Monitor} title="Controlling a PC isn't open for your account yet" />
    </SettingsSection>
  );
}

function Devices({ initial, now }: { initial: Device[]; now: number }) {
  const [devices, setDevices] = useState(initial);
  const [removing, setRemoving] = useState<Device | null>(null);
  const [pairing, setPairing] = useState(false);
  /** The PC a change is being saved for. What the page shows changes only once the server agreed. */
  const [busy, setBusy] = useState<string | null>(null);
  const toast = useToast();
  const skipWaiting = useFresh(initial, setDevices, busy !== null);
  useFocusRefresh();

  const failed = (what: string, error: string) => toast({ title: `Couldn't ${what}`, description: error, tone: "danger" });
  const forget = (id: string) => setDevices((list) => list.filter((x) => x.id !== id));
  const put = (d: Device) => setDevices((list) => (list.some((x) => x.id === d.id) ? list.map((x) => (x.id === d.id ? d : x)) : [...list, d]));

  /** One change at a time, on one PC. */
  const save = async <R extends { ok: boolean }>(d: Device, change: () => Promise<R>): Promise<R> => {
    setBusy(d.id);
    const res = await change();
    if (res.ok) skipWaiting();
    setBusy(null);
    return res;
  };

  const togglePause = async (d: Device) => {
    const paused = d.status !== "paused";
    const res = await save(d, () => actions.setDevicePaused(d.id, paused));
    if (!res.ok) {
      if (res.gone) forget(d.id);
      failed(`${paused ? "pause" : "resume"} ${d.name}`, res.error);
      return;
    }
    put(res.device);
    toast({
      title: paused ? `${d.name} paused` : `${d.name} resumed`,
      description: paused ? "BudByte won't do anything on it until you resume." : "BudByte can act on it again.",
    });
  };

  const askEveryTime = async (d: Device) => {
    const res = await save(d, () => actions.askEveryTime(d.id));
    if (!res.ok) return failed(`change ${d.name}`, res.error);
    put({ ...d, always: [] });
    toast({ title: `BudByte asks every time on ${d.name}` });
  };

  const remove = async (d: Device) => {
    setRemoving(null);
    const res = await save(d, () => actions.removeDevice(d.id));
    if (!res.ok) return failed(`remove ${d.name}`, res.error);
    forget(d.id);
    toast({ title: `${d.name} removed`, description: "You can pair it again any time." });
  };

  const paired = (d: Device) => {
    setPairing(false);
    skipWaiting();
    put(d);
    toast({ title: `${d.name} is paired`, description: "Choose on the PC which folders, apps and sites BudByte may open." });
  };

  return (
    <SettingsSection
      id="devices"
      title="Devices"
      description={ABOUT}
    >
      <ul className="flex flex-col gap-3">
        <AnimatePresence initial={false} mode="popLayout">
          {devices.map((d) => {
            const Icon = d.name.toLowerCase().includes("laptop") ? Laptop : Monitor;
            return (
              <motion.li
                key={d.id}
                layout
                exit={{ opacity: 0, scale: 0.96, transition: { duration: duration.fast } }}
                transition={spring.gentle}
                className="flex flex-wrap items-center gap-x-4 gap-y-3 rounded-lg border border-border bg-surface px-4 py-3.5 sm:px-5"
              >
                <span className="grid size-11 shrink-0 place-items-center rounded-md bg-surface-2 text-fg-muted" aria-hidden="true">
                  <Icon className="size-5" />
                </span>
                <div className="min-w-[60%] flex-1 sm:min-w-0">
                  <p className="break-words font-medium">{d.name}</p>
                  <p className="inline-flex items-center gap-2 text-[0.875rem] text-fg-muted">
                    <span className={cn("size-2 shrink-0 rounded-full", STATUS[d.status].dot)} aria-hidden="true" />
                    {STATUS[d.status].label}
                    {d.status === "offline" && (d.lastSeenAt ? `, last seen ${formatRelative(d.lastSeenAt, now)}` : ", not connected yet")}
                  </p>
                  <p className="text-[0.875rem] text-fg-muted">Paired {formatRelative(d.pairedAt, now)}</p>
                </div>
                <div className="flex gap-1 pl-15 sm:pl-0">
                  <Button variant="secondary" size="sm" disabled={busy !== null} onClick={() => void togglePause(d)}>
                    {d.status === "paused" ? <Play aria-hidden="true" /> : <Pause aria-hidden="true" />}
                    {d.status === "paused" ? "Resume" : "Pause"}
                    <span className="sr-only"> {d.name}</span>
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove ${d.name}`}
                    title="Remove"
                    disabled={busy !== null}
                    onClick={() => setRemoving(d)}
                    className="text-fg-muted hover:text-danger"
                  >
                    <Trash2 aria-hidden="true" />
                  </Button>
                </div>
                {d.always.length > 0 && (
                  <div className="flex w-full flex-wrap items-center justify-between gap-x-4 gap-y-1 border-t border-border pt-2">
                    <p className="min-w-0 text-[0.875rem] text-fg-muted">Runs without asking: {d.always.join(", ")}</p>
                    <Button variant="ghost" size="sm" disabled={busy !== null} onClick={() => void askEveryTime(d)}>
                      Ask every time
                      <span className="sr-only"> on {d.name}</span>
                    </Button>
                  </div>
                )}
              </motion.li>
            );
          })}
        </AnimatePresence>
      </ul>

      {devices.length === 0 && (
        <EmptyState icon={Monitor} title="No PC paired yet">
          Start BudByte on your Windows PC and choose &quot;Get a code&quot;. Then type that code here, or send it on Telegram.
        </EmptyState>
      )}

      <Button variant="secondary" className="mt-3" onClick={() => setPairing(true)}>
        <Plus aria-hidden="true" />
        Pair a new device
      </Button>
      <PairDialog open={pairing} onClose={() => setPairing(false)} onPaired={paired} />

      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={removing ? `Remove ${removing.name}?` : "Remove device?"}
        description="BudByte will stop acting on this computer right away and forget its pairing. You can pair it again later."
        confirm={
          <Button variant="danger" onClick={() => removing && void remove(removing)}>
            Remove device
          </Button>
        }
      />
    </SettingsSection>
  );
}
