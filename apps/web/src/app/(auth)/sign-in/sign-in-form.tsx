"use client";

import { Loader2, Mail, MailCheck, Send } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";
import { actions } from "@/lib/data/actions";
import { duration, ease } from "@/lib/motion";

type Stage = "form" | "telegram" | "sent";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

const swap = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: -8 },
  transition: { duration: duration.base, ease: ease.out },
};

export function SignInForm() {
  const router = useRouter();
  const [stage, setStage] = useState<Stage>("form");
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const fieldId = useId();
  const errorId = `${fieldId}-error`;

  const withTelegram = async () => {
    setError(null);
    setStage("telegram");
    const res = await actions.signInWithTelegram();
    if (res.ok) {
      router.push("/onboarding");
    } else {
      setStage("form");
      setError("Telegram didn't answer. Try again, or use email.");
    }
  };

  const withEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!EMAIL.test(email.trim())) {
      setError("Enter an email like name@example.com.");
      return;
    }
    setError(null);
    setSending(true);
    const res = await actions.requestSignInLink(email.trim());
    setSending(false);
    if (res.ok) setStage("sent");
    else setError("We couldn't send the link. Check the address and try again.");
  };

  return (
    <div className="mt-8">
      <AnimatePresence mode="wait" initial={false}>
        {stage === "form" && (
          <motion.div key="form" {...swap} className="flex flex-col gap-6">
            <div>
              <Button size="lg" className="w-full" onClick={() => void withTelegram()}>
                <Send aria-hidden="true" />
                Continue with Telegram
              </Button>
              <p className="mt-2 text-[0.9375rem] text-fg-muted">
                The fastest way. BudByte lives in Telegram too, so your chats are already there.
              </p>
            </div>

            <div className="flex items-center gap-3 text-[0.875rem] text-fg-muted" aria-hidden="true">
              <span className="h-px flex-1 bg-border" />
              or
              <span className="h-px flex-1 bg-border" />
            </div>

            <form onSubmit={withEmail} noValidate className="flex flex-col gap-3">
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
                {sending ? <Loader2 className="animate-spin" aria-hidden="true" /> : <Mail aria-hidden="true" />}
                {sending ? "Sending…" : "Email me a sign-in link"}
              </Button>
              <p className="text-[0.9375rem] text-fg-muted">No password. The link works once and expires in 15 minutes.</p>
            </form>

            <Card className="border-dashed bg-surface-2 p-4 text-[0.9375rem] text-fg-muted shadow-none sm:p-4">
              <strong className="font-semibold text-fg">Preview:</strong> sign-in isn&apos;t connected yet. Either button takes you into
              the set-up so you can see the flow.
            </Card>
          </motion.div>
        )}

        {stage === "telegram" && (
          <motion.div key="telegram" {...swap} role="status">
            <Card className="flex items-start gap-4">
              <Loader2 className="mt-0.5 size-6 shrink-0 animate-spin text-primary" aria-hidden="true" />
              <div>
                <p className="font-semibold">Waiting for Telegram…</p>
                <p className="text-fg-muted">Confirm in the Telegram window that just opened. This page moves on by itself.</p>
              </div>
            </Card>
          </motion.div>
        )}

        {stage === "sent" && (
          <motion.div key="sent" {...swap} role="status" className="flex flex-col gap-4">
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
              <Button variant="ghost" onClick={() => setStage("form")}>
                Use a different email
              </Button>
              <Button asChild variant="secondary">
                <Link href="/onboarding">Continue the preview</Link>
              </Button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
