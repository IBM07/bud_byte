"use client";

import { Loader2, Mail, MailCheck } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";
import { actions } from "@/lib/data/actions";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

/**
 * Magic-link email sign-in. Kept for later but hidden behind NEXT_PUBLIC_EMAIL_LOGIN
 * (see sign-in-form.tsx): the API only supports Telegram sign-in for now.
 */
export function EmailForm() {
  const [sent, setSent] = useState(false);
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const fieldId = useId();
  const errorId = `${fieldId}-error`;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!EMAIL.test(email.trim())) {
      setError("Enter an email like name@example.com.");
      return;
    }
    setError(null);
    setSending(true);
    const res = await actions.requestSignInLink(email.trim());
    setSending(false);
    if (res.ok) setSent(true);
    else setError("We couldn't send the link. Check the address and try again.");
  };

  if (sent) {
    return (
      <div role="status" className="flex flex-col gap-4">
        <Card className="flex items-start gap-4">
          <MailCheck className="mt-0.5 size-6 shrink-0 text-success" aria-hidden="true" />
          <div className="min-w-0">
            <p className="font-semibold">Check your email</p>
            <p className="text-fg-muted [overflow-wrap:anywhere]">
              We sent a sign-in link to <span className="font-medium text-fg">{email.trim()}</span>. It works once and expires in 15
              minutes.
            </p>
          </div>
        </Card>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" onClick={() => setSent(false)}>
            Use a different email
          </Button>
          <Button asChild variant="secondary">
            <Link href="/onboarding">Continue the preview</Link>
          </Button>
        </div>
      </div>
    );
  }

  return (
    <>
      <div className="flex items-center gap-3 text-[0.875rem] text-fg-muted" aria-hidden="true">
        <span className="h-px flex-1 bg-border" />
        or
        <span className="h-px flex-1 bg-border" />
      </div>
      <form onSubmit={submit} noValidate className="flex flex-col gap-3">
        <label htmlFor={fieldId} className="font-semibold">
          Email
        </label>
        <input
          id={fieldId}
          type="email"
          inputMode="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
          placeholder="you@example.com"
          className="min-h-11 w-full rounded-md border border-border bg-bg px-3 outline-none focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-primary/25 aria-[invalid=true]:border-danger"
        />
        {error && (
          <p id={errorId} role="alert" className="text-[0.9375rem] text-danger">
            {error}
          </p>
        )}
        <Button type="submit" variant="secondary" size="lg" disabled={sending}>
          {sending ? <Loader2 className="animate-spin motion-reduce:animate-none" aria-hidden="true" /> : <Mail aria-hidden="true" />}
          {sending ? "Sending…" : "Email me a sign-in link"}
        </Button>
        <p className="text-[0.9375rem] text-fg-muted">No password. The link works once and expires in 15 minutes.</p>
      </form>
    </>
  );
}
