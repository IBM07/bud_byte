"use client";

import { Download, Trash2 } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Card } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { actions } from "@/lib/data/actions";

import { SettingsSection } from "./section";

const PHRASE = "delete my account";

export function DataSection() {
  const [confirming, setConfirming] = useState(false);
  const [typed, setTyped] = useState("");
  const [exporting, setExporting] = useState(false);
  const toast = useToast();
  const fieldId = useId();
  const matches = typed.trim().toLowerCase() === PHRASE;

  const exportData = async () => {
    setExporting(true);
    const res = await actions.requestExport();
    setExporting(false);
    toast(
      res.ok
        ? { title: "Export started", description: "BudByte will send you a download link on Telegram when it's ready." }
        : { title: "Couldn't start the export", description: "Try again in a minute.", tone: "danger" },
    );
  };

  const deleteAccount = async () => {
    const res = await actions.deleteAccount();
    setConfirming(false);
    setTyped("");
    toast(
      res.ok
        ? { title: "Preview: nothing was deleted", description: "In the real app this erases your account and everything in it." }
        : { title: "Couldn't delete your account", tone: "danger" },
    );
  };

  return (
    <SettingsSection
      id="data"
      preview
      title="Your data"
      description="BudByte stores what you tell it so it can remember for you. Free AI providers may use messages to improve their models."
    >
      <Card className="flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <p className="font-semibold">Download everything</p>
            <p className="text-[0.9375rem] text-fg-muted">Memories, to-dos, chats, your profile and the activity log, as a zip file.</p>
          </div>
          <Button variant="secondary" onClick={() => void exportData()} disabled={exporting}>
            <Download aria-hidden="true" />
            {exporting ? "Starting…" : "Export my data"}
          </Button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-danger/30 bg-danger-soft/50 p-4">
          <div className="min-w-0">
            <p className="font-semibold text-danger">Delete your account</p>
            <p className="text-[0.9375rem] text-fg-muted">Erases everything for good. This can&apos;t be undone.</p>
          </div>
          <Button variant="danger" onClick={() => setConfirming(true)}>
            <Trash2 aria-hidden="true" />
            Delete account
          </Button>
        </div>
      </Card>

      <ConfirmDialog
        open={confirming}
        onOpenChange={(open) => {
          setConfirming(open);
          if (!open) setTyped("");
        }}
        title="Delete your account?"
        description="Every memory, to-do, chat and device pairing is erased right away. Export your data first if you might want it."
        confirm={
          <Button
            variant="danger"
            disabled={!matches}
            onClick={(e) => {
              e.preventDefault();
              if (matches) void deleteAccount();
            }}
          >
            Delete forever
          </Button>
        }
      >
        <label htmlFor={fieldId} className="block text-[0.9375rem]">
          Type <span className="font-semibold">{PHRASE}</span> to confirm
        </label>
        <input
          id={fieldId}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          autoComplete="off"
          spellCheck={false}
          className="mt-2 min-h-11 w-full rounded-md border border-border bg-bg px-3 outline-none focus-visible:border-danger focus-visible:ring-2 focus-visible:ring-danger/25"
        />
      </ConfirmDialog>
    </SettingsSection>
  );
}
