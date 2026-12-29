"use client";

import { Download, Loader2, Trash2 } from "lucide-react";
import { useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Card } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { actions } from "@/lib/data/actions";
import { forgetThisBrowser } from "@/lib/telegram-login";

import { SettingsSection } from "./section";

const PHRASE = "delete my account";

export function DataSection() {
  const [asking, setAsking] = useState(false);
  return (
    <SettingsSection
      id="data"
      title="Your data"
      description="BudByte stores what you tell it so it can remember for you. Free AI providers may use messages to improve their models."
    >
      <Card className="flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <p className="font-semibold">Download everything</p>
            <p className="text-[0.9375rem] text-fg-muted">Memories, to-dos, chats, your profile and the activity log, as a zip file.</p>
          </div>
          <ExportButton />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-6">
          <div className="min-w-0">
            <p className="font-semibold">Delete your account</p>
            <p className="text-[0.9375rem] text-fg-muted">Erases everything for good.</p>
          </div>
          <Button variant="secondary" onClick={() => setAsking(true)}>
            <Trash2 aria-hidden="true" />
            Delete account
          </Button>
        </div>
      </Card>
      <DeleteDialog open={asking} onOpenChange={setAsking} />
    </SettingsSection>
  );
}

function ExportButton() {
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  const download = async () => {
    setBusy(true);
    const res = await actions.exportData();
    setBusy(false);
    if (!res.ok) {
      toast({ title: "Couldn't download your data", description: res.error, tone: "danger" });
      return;
    }
    const url = URL.createObjectURL(res.file);
    const link = document.createElement("a");
    link.href = url;
    link.download = res.name;
    link.click();
    // Some browsers read the file after the click returns.
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  };

  return (
    <Button variant="secondary" disabled={busy} onClick={() => void download()}>
      {busy ? <Loader2 className="animate-spin motion-reduce:animate-none" aria-hidden="true" /> : <Download aria-hidden="true" />}
      Export my data
    </Button>
  );
}

function DeleteDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const id = useId();
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const unsure = useRef(false); // an earlier try may have worked

  const change = (next: boolean) => {
    if (busy) return;
    setTyped("");
    setError(null);
    onOpenChange(next);
  };

  const erase = async () => {
    setBusy(true);
    setError(null);
    const res = await actions.deleteAccount(typed, unsure.current);
    if (!res.ok) {
      unsure.current ||= res.unsure ?? false;
      setBusy(false);
      setError(res.error);
      return;
    }
    forgetThisBrowser();
    // A full page load, so nothing of the account stays in memory.
    window.location.replace("/sign-in?deleted=1");
  };

  return (
    <ConfirmDialog
      open={open}
      onOpenChange={change}
      title="Delete your account?"
      description="Your memories, to-dos, chats, profile and settings are erased, here and on Telegram. Nobody can bring them back."
      confirm={
        <Button
          variant="danger"
          disabled={busy || typed.trim().toLowerCase() !== PHRASE}
          onClick={(e) => {
            e.preventDefault(); // stay open until the server says it is done
            void erase();
          }}
        >
          {busy && <Loader2 className="animate-spin motion-reduce:animate-none" aria-hidden="true" />}
          Delete everything
        </Button>
      }
    >
      <div className="flex flex-col gap-4">
        <div className="text-[0.9375rem] text-fg-muted">
          <p className="font-medium text-fg">What BudByte can&apos;t erase</p>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            <li>Messages in your own Telegram chat</li>
            <li>What was already sent to the AI services that write replies</li>
            <li>Database backups, which are gone within days</li>
          </ul>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-[0.9375rem]">Want a copy first?</p>
          <ExportButton />
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor={id} className="font-medium">
            Type &ldquo;{PHRASE}&rdquo; to confirm
          </label>
          <input
            id={id}
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? `${id}-error` : undefined}
            className="min-h-12 w-full rounded-md border border-border bg-bg px-3 outline-none transition-[border-color,box-shadow] duration-(--duration-fast) focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-primary/25"
          />
          {error && (
            <p id={`${id}-error`} role="alert" className="text-[0.9375rem] text-danger">
              {error}
            </p>
          )}
        </div>
      </div>
    </ConfirmDialog>
  );
}
