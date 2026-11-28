"use client";

import { KeyRound } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { Chip } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/cn";
import { actions } from "@/lib/data/actions";
import type { Provider } from "@/lib/data/types";

import { SettingsSection } from "./section";

const STATUS: Record<Provider["status"], { label: string; dot: string }> = {
  healthy: { label: "Working", dot: "bg-success" },
  "cooling-down": { label: "Busy, resting a few minutes", dot: "bg-warning" },
  down: { label: "Not responding", dot: "bg-danger" },
};

export function ProvidersSection({ initial }: { initial: Provider[] }) {
  const [providers, setProviders] = useState(initial);
  const [editing, setEditing] = useState<Provider | null>(null);
  const toast = useToast();

  const setByok = (id: string, byok: boolean) =>
    setProviders((list) => list.map((p) => (p.id === id ? { ...p, byok } : p)));

  const remove = async (p: Provider) => {
    setByok(p.id, false);
    const res = await actions.removeProviderKey(p.id);
    if (!res.ok) {
      setByok(p.id, true);
      toast({ title: "Couldn't remove the key", tone: "danger" });
      return;
    }
    toast({ title: "Key removed", description: `${p.name} is back on the shared free tier.` });
  };

  return (
    <SettingsSection
      id="providers"
      title="AI providers"
      description="BudByte tries these in order and moves to the next one if a provider is busy. Add your own key for any of them to skip the shared limits."
    >
      <ol className="divide-y divide-border rounded-lg border border-border bg-surface">
        {providers.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3.5 sm:px-5">
            <div className="min-w-0 flex-1">
              <p className="font-medium">{p.name}</p>
              <p className="text-[0.9375rem] text-fg-muted">{p.role}</p>
              <p className="mt-1 inline-flex items-center gap-2 text-[0.875rem] text-fg-muted">
                <span className={cn("size-2 rounded-full", STATUS[p.status].dot)} aria-hidden="true" />
                {STATUS[p.status].label}
              </p>
            </div>
            {p.byok ? (
              <div className="flex items-center gap-2">
                <Chip tone="primary">
                  <KeyRound aria-hidden="true" />
                  Your key
                </Chip>
                <Button variant="ghost" size="sm" onClick={() => void remove(p)} aria-label={`Remove your ${p.name} key`}>
                  Remove
                </Button>
              </div>
            ) : (
              <Button variant="secondary" size="sm" onClick={() => setEditing(p)} aria-label={`Add your own ${p.name} key`}>
                <KeyRound aria-hidden="true" />
                Add your key
              </Button>
            )}
          </li>
        ))}
      </ol>

      <KeyDialog
        provider={editing}
        onClose={() => setEditing(null)}
        onSaved={(p) => {
          setByok(p.id, true);
          setEditing(null);
          toast({ title: "Key saved", description: `${p.name} now uses your key first.` });
        }}
      />
    </SettingsSection>
  );
}

function KeyDialog({
  provider,
  onClose,
  onSaved,
}: {
  provider: Provider | null;
  onClose: () => void;
  onSaved: (p: Provider) => void;
}) {
  const [key, setKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const fieldId = useId();

  const close = () => {
    setKey("");
    setError(null);
    onClose();
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!provider) return;
    const value = key.trim();
    if (value.length < 20) {
      setError("That looks too short for an API key. Copy the whole key from your provider's dashboard.");
      return;
    }
    setSaving(true);
    const res = await actions.setProviderKey(provider.id, value);
    setSaving(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    setKey("");
    setError(null);
    onSaved(provider);
  };

  return (
    <Modal
      open={provider !== null}
      onOpenChange={(open) => !open && close()}
      title={provider ? `Use your own ${provider.name} key` : "Add a key"}
      description="BudByte checks the key with the provider, then stores it encrypted. It's only used for your messages, and you can remove it any time."
    >
      <form onSubmit={submit} className="flex flex-col gap-3" noValidate>
        <label htmlFor={fieldId} className="font-medium">
          API key
        </label>
        <input
          id={fieldId}
          type="password"
          value={key}
          onChange={(e) => {
            setKey(e.target.value);
            setError(null);
          }}
          autoComplete="off"
          spellCheck={false}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${fieldId}-error` : undefined}
          className={cn(
            "min-h-12 w-full rounded-md border bg-bg px-3 font-mono text-[0.9375rem] outline-none transition-[border-color,box-shadow] duration-(--duration-fast) focus-visible:ring-2",
            error ? "border-danger focus-visible:ring-danger/25" : "border-border focus-visible:border-primary focus-visible:ring-primary/25",
          )}
        />
        {error && (
          <p id={`${fieldId}-error`} className="text-[0.9375rem] text-danger">
            {error}
          </p>
        )}
        <div className="mt-2 flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={close}>
            Cancel
          </Button>
          <Button type="submit" disabled={saving}>
            {saving ? "Checking key…" : "Save key"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
