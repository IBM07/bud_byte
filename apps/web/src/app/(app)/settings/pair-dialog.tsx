"use client";

import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { cleanCode } from "@/lib/approvals";
import { cn } from "@/lib/cn";
import { actions } from "@/lib/data/actions";
import type { Device } from "@/lib/data/types";

type Claimed = { code: string; name: string; options: string[] };

/**
 * Pairs a PC in two steps: the code it shows, then the number beside it. The number proves that the
 * code came from the PC in front of you, and there is one try.
 */
export function PairDialog({ open, onClose, onPaired }: { open: boolean; onClose: () => void; onPaired: (d: Device) => void }) {
  const [code, setCode] = useState("");
  const [claimed, setClaimed] = useState<Claimed | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const fieldId = useId();

  const reset = () => {
    setCode("");
    setClaimed(null);
    setError(null);
  };
  const close = () => {
    reset();
    onClose();
  };

  const claim = async (e: React.FormEvent) => {
    e.preventDefault();
    const typed = cleanCode(code);
    if (typed.length !== 9) {
      setError("The code has 8 letters and digits, like ABCD-EFGH.");
      return;
    }
    setBusy(true);
    const res = await actions.claimPairing(typed);
    setBusy(false);
    if (!res.ok) return setError(res.error);
    setError(null);
    setClaimed({ code: typed, name: res.name, options: res.options });
  };

  const pick = async (number: string) => {
    if (!claimed) return;
    setBusy(true);
    const res = await actions.confirmPairing(claimed.code, number);
    setBusy(false);
    reset();
    if (res.ok) onPaired(res.device);
    else setError(res.error);
  };

  return (
    <Modal
      open={open}
      // Not while an answer is on its way: it may still pair the PC.
      onOpenChange={(next) => !next && !busy && close()}
      title={claimed ? `Which number does ${claimed.name} show?` : "Pair a PC"}
      description={
        claimed
          ? "Pick the one next to the code. If it isn't here, close this: the code belongs to another PC."
          : 'Start BudByte on your Windows PC, choose "Get a code" and type it here.'
      }
    >
      {claimed ? (
        <div className="grid grid-cols-3 gap-3">
          {claimed.options.map((n) => (
            <Button
              key={n}
              variant="secondary"
              disabled={busy}
              onClick={() => void pick(n)}
              className="min-h-16 font-display text-[1.75rem] font-bold tabular-nums"
            >
              {n}
            </Button>
          ))}
        </div>
      ) : (
        <form onSubmit={claim} className="flex flex-col gap-3" noValidate>
          <label htmlFor={fieldId} className="font-medium">
            Code from your PC
          </label>
          <input
            id={fieldId}
            value={code}
            onChange={(e) => {
              setCode(e.target.value);
              setError(null);
            }}
            placeholder="ABCD-EFGH"
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? `${fieldId}-error` : undefined}
            className={cn(
              "min-h-14 w-full rounded-md border bg-bg px-3 font-mono text-[1.375rem] uppercase outline-none transition-[border-color,box-shadow] duration-(--duration-fast) placeholder:text-fg-muted/60 focus-visible:ring-2",
              error ? "border-danger focus-visible:ring-danger/25" : "border-border focus-visible:border-primary focus-visible:ring-primary/25",
            )}
          />
          {error && (
            <p id={`${fieldId}-error`} role="alert" className="text-[0.9375rem] text-danger">
              {error}
            </p>
          )}
          <div className="mt-2 flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={close} disabled={busy}>
              Cancel
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? "Checking…" : "Continue"}
            </Button>
          </div>
        </form>
      )}
    </Modal>
  );
}
