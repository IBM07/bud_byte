"use client";

import { Laptop, Monitor, Pause, Play, Plus, Trash2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/cn";
import { actions } from "@/lib/data/actions";
import type { Device } from "@/lib/data/types";
import { formatRelative } from "@/lib/format";
import { duration, spring } from "@/lib/motion";

import { SettingsSection } from "./section";

const STATUS: Record<Device["status"], { label: string; dot: string }> = {
  online: { label: "Online", dot: "bg-success" },
  offline: { label: "Offline", dot: "bg-fg-muted" },
  paused: { label: "Paused: BudByte won't act on it", dot: "bg-warning" },
};

export function DevicesSection({ initial, now }: { initial: Device[]; now: number }) {
  const [devices, setDevices] = useState(initial);
  const [removing, setRemoving] = useState<Device | null>(null);
  const toast = useToast();

  const togglePause = async (d: Device) => {
    const paused = d.status !== "paused";
    const next: Device["status"] = paused ? "paused" : "online";
    setDevices((list) => list.map((x) => (x.id === d.id ? { ...x, status: next } : x)));
    const res = await actions.setDevicePaused(d.id, paused);
    if (!res.ok) {
      setDevices((list) => list.map((x) => (x.id === d.id ? d : x)));
      toast({ title: "Couldn't update the device", tone: "danger" });
      return;
    }
    toast({
      title: paused ? `${d.name} paused` : `${d.name} resumed`,
      description: paused ? "BudByte won't do anything on it until you resume." : "BudByte can act on it again, with your approval.",
    });
  };

  const remove = async (d: Device) => {
    setRemoving(null);
    setDevices((list) => list.filter((x) => x.id !== d.id));
    const res = await actions.removeDevice(d.id);
    if (!res.ok) {
      setDevices((list) => [...list, d]);
      toast({ title: "Couldn't remove the device", tone: "danger" });
      return;
    }
    toast({ title: `${d.name} removed`, description: "Pair it again any time from the desktop app." });
  };

  return (
    <SettingsSection
      id="devices"
      preview
      title="Devices"
      description="Computers BudByte can act on. It still asks before anything risky, and pausing a device stops all actions on it straight away."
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
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{d.name}</p>
                  <p className="inline-flex items-center gap-2 text-[0.875rem] text-fg-muted">
                    <span className={cn("size-2 rounded-full", STATUS[d.status].dot)} aria-hidden="true" />
                    {STATUS[d.status].label}
                    {d.status === "offline" && `, last seen ${formatRelative(d.lastSeenAt, now)}`}
                  </p>
                  <p className="text-[0.875rem] text-fg-muted">Paired {formatRelative(d.pairedAt, now)}</p>
                </div>
                <div className="flex gap-1">
                  {d.status !== "offline" && (
                    <Button variant="secondary" size="sm" onClick={() => void togglePause(d)}>
                      {d.status === "paused" ? <Play aria-hidden="true" /> : <Pause aria-hidden="true" />}
                      {d.status === "paused" ? "Resume" : "Pause"}
                      <span className="sr-only"> {d.name}</span>
                    </Button>
                  )}
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove ${d.name}`}
                    title="Remove"
                    onClick={() => setRemoving(d)}
                    className="text-fg-muted hover:text-danger"
                  >
                    <Trash2 aria-hidden="true" />
                  </Button>
                </div>
              </motion.li>
            );
          })}
        </AnimatePresence>
      </ul>

      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1">
        <Button variant="secondary" disabled aria-describedby="pair-later">
          <Plus aria-hidden="true" />
          Pair a new device
        </Button>
        <p id="pair-later" className="text-[0.9375rem] text-fg-muted">
          Coming later, with the desktop app.
        </p>
      </div>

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
