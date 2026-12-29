"use client";

import { ExternalLink, Loader2, RotateCw, Send, TriangleAlert } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";
import { duration, ease } from "@/lib/motion";
import {
  hasOnboarded,
  pollTelegramLogin,
  RateLimited,
  rememberBot,
  safeNext,
  startTelegramLogin,
  telegramAppLink,
  type LoginStart,
} from "@/lib/telegram-login";

import { EmailForm } from "./email-form";

const POLL_MS = 1500;
const HIDDEN_POLL_MS = 4000;
const SLOW_AFTER_MS = 5000;
const RESUME_KEY = "bb_login";
// Feature flag: the magic-link email form stays in the code but is hidden until the API supports it.
const EMAIL_LOGIN = process.env.NEXT_PUBLIC_EMAIL_LOGIN === "true";

type Stage = "idle" | "starting" | "waiting" | "expired" | "conflict" | "denied" | "error";

const FAILURES = {
  expired: { title: "That link expired", body: "Sign-in links work for ten minutes. Get a fresh one and tap Start again." },
  conflict: {
    title: "That Telegram account is linked elsewhere",
    body: "It already belongs to a different BudByte account, and nothing was merged. Sign in with that account, or ask for help.",
  },
  denied: {
    title: "Sign-in was cancelled",
    body: "The number tapped in Telegram didn't match, or you tapped Cancel. Nobody was signed in. Get a new link to try again.",
  },
} as const;

const swap = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: -8 },
  transition: { duration: duration.base, ease: ease.out },
};

function formatRemaining(seconds: number) {
  const m = Math.floor(seconds / 60);
  return `${m}:${String(seconds % 60).padStart(2, "0")}`;
}

function clearResume() {
  try {
    window.sessionStorage.removeItem(RESUME_KEY);
  } catch {
    // ignore
  }
}

export function SignInForm() {
  const router = useRouter();
  const [stage, setStage] = useState<Stage>("idle");
  const [flow, setFlow] = useState<LoginStart | null>(null);
  const [remaining, setRemaining] = useState(0);
  const [awake, setAwake] = useState(false);
  const [slowFired, setSlowFired] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const startCtl = useRef<AbortController | null>(null);

  const finish = useCallback(() => {
    clearResume();
    const next = safeNext(new URLSearchParams(window.location.search).get("next"));
    router.replace(hasOnboarded() ? (next ?? "/today") : "/onboarding");
  }, [router]);

  const begin = async () => {
    setError(null);
    setAwake(false);
    setSlowFired(false);
    setStage("starting");
    const ctl = new AbortController();
    startCtl.current = ctl;
    try {
      const started = await startTelegramLogin(ctl.signal);
      rememberBot(started.deep_link);
      try {
        window.sessionStorage.setItem(RESUME_KEY, JSON.stringify(started));
      } catch {
        // ignore
      }
      setFlow(started);
      setRemaining(Math.max(0, Math.round((Date.parse(started.expires_at) - Date.now()) / 1000)));
      setStage("waiting");
    } catch (err) {
      if (ctl.signal.aborted) return;
      setStage("error");
      setError(
        err instanceof RateLimited
          ? "That's a lot of tries in a row. Wait a minute, then try again."
          : "BudByte didn't answer. Check your connection and try again.",
      );
    }
  };

  const cancel = () => {
    startCtl.current?.abort();
    clearResume();
    setFlow(null);
    setStage("idle");
  };

  // Resume after a same-tab trip to Telegram on a phone.
  useEffect(() => {
    void (async () => {
      try {
        const saved = window.sessionStorage.getItem(RESUME_KEY);
        if (!saved) return;
        const f = JSON.parse(saved) as LoginStart;
        if (!f.match_number) return;
        const left = Math.round((Date.parse(f.expires_at) - Date.now()) / 1000);
        if (left <= 0) return;
        setFlow(f);
        setRemaining(left);
        setStage("waiting");
      } catch {
        // ignore a corrupt entry
      }
    })();
  }, []);

  // Countdown to the code's expiry.
  useEffect(() => {
    if (stage !== "waiting") return;
    const deadline = flow ? Date.parse(flow.expires_at) : 0;
    const id = window.setInterval(() => {
      const left = Math.max(0, Math.round((deadline - Date.now()) / 1000));
      setRemaining(left);
      if (left === 0) setStage("expired");
    }, 1000);
    return () => window.clearInterval(id);
  }, [stage, flow]);

  // Cold-start patience: tell the user if nothing has answered for a while.
  useEffect(() => {
    if (awake || (stage !== "starting" && stage !== "waiting")) return;
    const id = window.setTimeout(() => setSlowFired(true), SLOW_AFTER_MS);
    return () => window.clearTimeout(id);
  }, [awake, stage]);

  // Poll every 1.5 s, slower while the tab is hidden (never stop: embedded browsers such as
  // VS Code's can stay "hidden" and never fire visibilitychange), and check at once on return.
  useEffect(() => {
    if (stage !== "waiting" || !flow) return;
    const ctl = new AbortController();
    let timer: number | undefined;
    let inFlight = false;
    let failures = 0;

    const tick = async () => {
      if (inFlight || ctl.signal.aborted) return;
      window.clearTimeout(timer);
      inFlight = true;
      try {
        const res = await pollTelegramLogin(flow.code, ctl.signal);
        failures = 0;
        setAwake(true);
        if (res.status === "done") return finish();
        if (res.status === "expired") return setStage("expired");
        if (res.status === "conflict") return setStage("conflict");
        if (res.status === "denied") return setStage("denied");
      } catch (err) {
        if (ctl.signal.aborted) return;
        // Keep going through hiccups: a cold API or a flaky phone connection is not a failure.
        failures += err instanceof RateLimited ? 3 : 1;
      } finally {
        inFlight = false;
      }
      const base = document.hidden ? HIDDEN_POLL_MS : POLL_MS;
      timer = window.setTimeout(() => void tick(), Math.min(base * (1 + failures), 8000));
    };

    const onReturn = () => {
      if (!document.hidden) void tick();
    };
    document.addEventListener("visibilitychange", onReturn);
    window.addEventListener("focus", onReturn);
    window.addEventListener("pageshow", onReturn);
    timer = window.setTimeout(() => void tick(), POLL_MS);
    return () => {
      ctl.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onReturn);
      window.removeEventListener("focus", onReturn);
      window.removeEventListener("pageshow", onReturn);
    };
  }, [stage, flow, finish]);

  const waking = slowFired && !awake;
  const appLink = flow && telegramAppLink(flow.deep_link);

  return (
    <div className="mt-8">
      <AnimatePresence mode="wait" initial={false}>
        {(stage === "idle" || stage === "starting" || stage === "error") && (
          <motion.div key="form" {...swap} className="flex flex-col gap-6">
            <div>
              <Button size="lg" className="w-full" disabled={stage === "starting"} onClick={() => void begin()}>
                {stage === "starting" ? <Loader2 className="animate-spin motion-reduce:animate-none" aria-hidden="true" /> : <Send aria-hidden="true" />}
                {stage === "starting" ? "Getting your link…" : "Continue with Telegram"}
              </Button>
              <p className="mt-2 text-[0.9375rem] text-fg-muted">
                The fastest way. BudByte lives in Telegram too, so your chats are already there.
              </p>
              {stage === "starting" && waking && (
                <p role="status" className="mt-3 text-[0.9375rem] text-fg-muted">
                  Waking BudByte up. The first request can take up to a minute, and then it&apos;s quick.
                </p>
              )}
              {error && (
                <p role="alert" className="mt-3 flex items-start gap-2 text-[0.9375rem] text-danger">
                  <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                  {error}
                </p>
              )}
            </div>
            {EMAIL_LOGIN && <EmailForm />}
          </motion.div>
        )}

        {stage === "waiting" && flow && (
          <motion.div key="waiting" {...swap} className="flex flex-col gap-4">
            <Card className="flex flex-col gap-4">
              <div>
                <p className="font-semibold">Tap this number in Telegram</p>
                <p className="font-display text-6xl font-bold tabular-nums text-primary" data-testid="match-number">
                  {flow.match_number}
                </p>
              </div>
              <p className="text-fg-muted">
                Open Telegram, tap <strong className="font-semibold text-fg">Start</strong>, then pick the same number. Never confirm a
                sign-in you didn&apos;t start here.
              </p>
              <div role="status" aria-live="polite" className="flex items-start gap-3">
                <Loader2 className="mt-0.5 size-5 shrink-0 animate-spin text-primary motion-reduce:animate-none" aria-hidden="true" />
                <div className="min-w-0">
                  <p>Waiting for you in Telegram. This page moves on by itself.</p>
                  {waking && <p className="mt-1 text-fg-muted">Waking BudByte up, this can take up to a minute the first time.</p>}
                  <p className="mt-1 text-[0.875rem] text-fg-muted">
                    This link works for <span className="tabular-nums">{formatRemaining(remaining)}</span>.
                  </p>
                </div>
              </div>
            </Card>
            <div className="flex flex-wrap gap-2">
              <Button asChild>
                <a href={flow.deep_link} target="_blank" rel="noopener noreferrer">
                  <ExternalLink aria-hidden="true" />
                  Open Telegram
                </a>
              </Button>
              {appLink && (
                <Button asChild variant="secondary">
                  <a href={appLink}>
                    <Send aria-hidden="true" />
                    Open the Telegram app
                  </a>
                </Button>
              )}
              <Button variant="ghost" onClick={cancel}>
                Cancel
              </Button>
            </div>
            <p className="text-[0.875rem] text-fg-muted">
              If the first button shows an error page, your network is blocking Telegram&apos;s website. Use the app button instead.
            </p>
          </motion.div>
        )}

        {(stage === "expired" || stage === "conflict" || stage === "denied") && (
          <motion.div key={stage} {...swap} className="flex flex-col gap-4">
            <Card className="flex items-start gap-4" role="alert">
              <TriangleAlert className="mt-0.5 size-6 shrink-0 text-warning" aria-hidden="true" />
              <div>
                <p className="font-semibold">{FAILURES[stage].title}</p>
                <p className="text-fg-muted">{FAILURES[stage].body}</p>
              </div>
            </Card>
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => void begin()}>
                <RotateCw aria-hidden="true" />
                Get a new link
              </Button>
              <Button variant="ghost" onClick={cancel}>
                Back
              </Button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
