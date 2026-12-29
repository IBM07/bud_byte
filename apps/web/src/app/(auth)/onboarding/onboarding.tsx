"use client";

import { ArrowLeft, BellRing, Brain, Check, Loader2, Send, ShieldCheck } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";

import { Button } from "@/components/ui/button";
import { QuietHoursNote } from "@/components/ui/quiet-hours-note";
import { Chip } from "@/components/ui/primitives";
import { cn } from "@/lib/cn";
import { actions } from "@/lib/data/actions";
import type { NudgePrefs } from "@/lib/data/types";
import { duration, ease, spring } from "@/lib/motion";
import { markOnboarded, rememberedBot } from "@/lib/telegram-login";
import { radioCard, TONES } from "@/lib/nudge-options";

const subscribeNever = () => () => {};

const STEPS = ["Welcome", "Telegram", "Nudges", "Done"] as const;

export interface TelegramInfo {
  /** Whether /me lists a Telegram identity. */
  linked: boolean;
  /** The linked Telegram username from /me (null when the account has none). */
  username: string | null;
  /** Bot username from NEXT_PUBLIC_TELEGRAM_BOT_USERNAME or the sign-in link; null when unknown. */
  bot: string | null;
}

export function Onboarding({ telegram: tg, nudges }: { telegram: TelegramInfo; nudges: NudgePrefs }) {
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [dir, setDir] = useState<1 | -1>(1);
  const [acknowledged, setAcknowledged] = useState(false);
  const telegram = tg.linked;
  // The bot username isn't in /me; fall back to what the sign-in link told us (read after hydration).
  const stored = useSyncExternalStore(subscribeNever, rememberedBot, () => null);
  const bot = tg.bot ?? stored;
  const [tone, setTone] = useState(nudges.tone);
  const [quiet, setQuiet] = useState(nudges.quietHours);
  const [finishing, setFinishing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const toneName = useId();

  const go = (next: number) => {
    setDir(next > step ? 1 : -1);
    setStep(next);
  };

  const finish = async () => {
    setFinishing(true);
    setError(null);
    const res = await actions.saveNudgePrefs(nudges, { ...nudges, tone, quietHours: quiet });
    if (res.ok) {
      markOnboarded();
      router.push("/today");
    } else {
      setFinishing(false);
      setError(`Your choices weren't saved. ${res.error}`);
    }
  };

  return (
    <div>
      <Progress step={step} />

      <div className="relative mt-8 overflow-hidden">
        <AnimatePresence mode="wait" initial={false} custom={dir}>
          <motion.div
            key={step}
            custom={dir}
            variants={{
              enter: (d: number) => ({ opacity: 0, x: d * 28 }),
              center: { opacity: 1, x: 0 },
              exit: (d: number) => ({ opacity: 0, x: d * -28 }),
            }}
            initial="enter"
            animate="center"
            exit="exit"
            transition={{ duration: duration.base, ease: ease.out }}
          >
            {step === 0 && (
              <Panel step={step} title="Your buddy remembers, so you don't have to">
                <ul className="mt-6 flex flex-col gap-4">
                  <Point icon={Brain} title="It remembers">
                    Tell it things in passing. It keeps them, and you can see, edit or forget any of them.
                  </Point>
                  <Point icon={BellRing} title="It follows up">
                    It nudges you about what you said you&apos;d do, at times that work for you.
                  </Point>
                  <Point icon={ShieldCheck} title="It asks first">
                    When it can act on your computer, risky things wait for your yes. Everything is logged.
                  </Point>
                </ul>
                <label className="mt-6 flex cursor-pointer items-start gap-3 rounded-md border border-border bg-surface p-3.5 has-[:checked]:border-primary has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-primary">
                  <input
                    type="checkbox"
                    checked={acknowledged}
                    onChange={(e) => setAcknowledged(e.target.checked)}
                    className="mt-1 size-4 accent-(--primary)"
                  />
                  <span className="text-[0.9375rem]">
                    I understand BudByte stores what I tell it, and that free AI providers may use messages to improve their models.
                  </span>
                </label>
                <Actions>
                  <Button size="lg" disabled={!acknowledged} onClick={() => go(1)}>
                    Continue
                  </Button>
                </Actions>
              </Panel>
            )}

            {step === 1 && (
              <Panel step={step} title="Connect Telegram">
                <p className="mt-3 text-fg-muted">
                  Telegram is how BudByte reaches you when you&apos;re away from your computer. Chat, approve actions and answer nudges from
                  your phone.
                </p>
                {telegram ? (
                  <div className="mt-6 flex flex-wrap items-center gap-3">
                    <Chip tone="success">
                      <Check aria-hidden="true" />
                      Telegram connected
                    </Chip>
                    <span className="font-medium">{tg.username ? `@${tg.username}` : "Your Telegram account"}</span>
                  </div>
                ) : null}
                <p className="mt-4 text-fg-muted">
                  {telegram
                    ? "You signed in with Telegram, so you're already linked. Send the bot a message any time to chat from your phone."
                    : "Open BudByte on Telegram and send /start to say hello."}
                </p>
                {bot && (
                  <div className="mt-5">
                    <Button asChild variant="secondary">
                      <a href={`https://telegram.me/${bot}?start=hello`} target="_blank" rel="noopener noreferrer">
                        <Send aria-hidden="true" />
                        Send /start to the bot
                      </a>
                    </Button>
                  </div>
                )}
                <Actions back={() => go(0)}>
                  <Button size="lg" variant={telegram ? "primary" : "secondary"} onClick={() => go(2)}>
                    {telegram ? "Continue" : "Skip for now"}
                  </Button>
                </Actions>
              </Panel>
            )}

            {step === 2 && (
              <Panel step={step} title="How should it nudge you?">
                <fieldset className="mt-5">
                  <legend className="font-semibold">Tone</legend>
                  <div className="mt-2 grid gap-2">
                    {TONES.map((t) => (
                      <label key={t.value} className={cn(radioCard, "flex-col")}>
                        <span className="flex items-center gap-2 font-medium">
                          <input
                            type="radio"
                            name={toneName}
                            value={t.value}
                            checked={tone === t.value}
                            onChange={() => setTone(t.value)}
                            className="size-4 accent-(--primary)"
                          />
                          {t.label}
                        </span>
                        <span className="text-[0.9375rem] text-fg-muted">&ldquo;{t.sample}&rdquo;</span>
                      </label>
                    ))}
                  </div>
                </fieldset>
                <fieldset className="mt-6">
                  <legend className="font-semibold">Quiet hours</legend>
                  <p className="text-[0.9375rem] text-fg-muted">No nudges between these times.</p>
                  <div className="mt-2 flex flex-wrap items-center gap-3">
                    <label className="flex items-center gap-2">
                      <span>From</span>
                      <input
                        type="time"
                        value={quiet.start}
                        onChange={(e) => setQuiet({ ...quiet, start: e.target.value })}
                        className="min-h-11 rounded-md border border-border bg-bg px-3 tabular-nums outline-none focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-primary/25"
                      />
                    </label>
                    <label className="flex items-center gap-2">
                      <span>to</span>
                      <input
                        type="time"
                        value={quiet.end}
                        onChange={(e) => setQuiet({ ...quiet, end: e.target.value })}
                        className="min-h-11 rounded-md border border-border bg-bg px-3 tabular-nums outline-none focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-primary/25"
                      />
                    </label>
                  </div>
                  <QuietHoursNote start={quiet.start} end={quiet.end} />
                </fieldset>
                <p className="mt-4 text-[0.875rem] text-fg-muted">You can change all of this later in Settings.</p>
                <Actions back={() => go(1)}>
                  <Button size="lg" disabled={!quiet.start || !quiet.end} onClick={() => go(3)}>
                    Continue
                  </Button>
                </Actions>
              </Panel>
            )}

            {step === 3 && (
              <Panel step={step} title="You're all set">
                <dl className="mt-5 flex flex-col divide-y divide-border rounded-lg border border-border bg-surface">
                  <Row label="Telegram">{telegram ? (tg.username ? `Connected as @${tg.username}` : "Connected") : "Not connected"}</Row>
                  <Row label="Nudge tone">{TONES.find((t) => t.value === tone)?.label}</Row>
                  <Row label="Quiet hours">
                    {quiet.start} to {quiet.end}
                  </Row>
                </dl>
                <p className="mt-5 text-fg-muted">
                  Want BudByte to help on your computer too? Install the desktop app later and pair it from Settings.
                </p>
                {error && (
                  <p role="alert" className="mt-3 text-[0.9375rem] text-danger">
                    {error}
                  </p>
                )}
                <Actions back={() => go(2)}>
                  <Button size="lg" disabled={finishing} onClick={() => void finish()}>
                    {finishing && <Loader2 className="animate-spin motion-reduce:animate-none" aria-hidden="true" />}
                    {finishing ? "Setting up…" : "Open BudByte"}
                  </Button>
                </Actions>
              </Panel>
            )}
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}

/** Step indicator. The ring is one shared element that slides between steps (layoutId). */
function Progress({ step }: { step: number }) {
  return (
    <div>
      <ol aria-label="Set-up progress" className="flex items-center">
        {STEPS.map((name, i) => {
          const done = i < step;
          return (
            <li
              key={name}
              aria-current={i === step ? "step" : undefined}
              className={cn("flex items-center", i < STEPS.length - 1 && "flex-1")}
            >
              <span
                className={cn(
                  "relative grid size-9 shrink-0 place-items-center rounded-full border text-[0.9375rem] font-semibold transition-colors duration-(--duration-base)",
                  done && "border-primary bg-primary text-on-primary",
                  i === step && "border-primary bg-primary-soft text-primary",
                  i > step && "border-border bg-surface text-fg-muted",
                )}
              >
                {i === step && (
                  <motion.span
                    layoutId="onboarding-ring"
                    transition={spring.snappy}
                    className="absolute -inset-1 rounded-full border-2 border-primary"
                    aria-hidden="true"
                  />
                )}
                {done ? <Check className="size-4" aria-hidden="true" /> : i + 1}
                <span className="sr-only">
                  {name}
                  {done ? ", done" : i === step ? ", current step" : ""}
                </span>
              </span>
              {i < STEPS.length - 1 && (
                <span className="relative mx-2 h-0.5 flex-1 overflow-hidden rounded-full bg-border" aria-hidden="true">
                  <motion.span
                    className="absolute inset-0 origin-left bg-primary"
                    initial={false}
                    animate={{ scaleX: i < step ? 1 : 0 }}
                    transition={{ duration: duration.slow, ease: ease.out }}
                  />
                </span>
              )}
            </li>
          );
        })}
      </ol>
      <p className="mt-3 text-[0.9375rem] text-fg-muted" aria-live="polite">
        Step {step + 1} of {STEPS.length}: {STEPS[step]}
      </p>
    </div>
  );
}

/** Moves focus to the heading when a step appears, so keyboard and screen-reader users land at the top. */
function Panel({ step, title, children }: { step: number; title: string; children: React.ReactNode }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (step > 0) ref.current?.focus({ preventScroll: true });
  }, [step]);
  return (
    <section>
      <h1 ref={ref} tabIndex={-1} className="text-[1.75rem] font-bold outline-none sm:text-[2.25rem]">
        {title}
      </h1>
      {children}
    </section>
  );
}

function Actions({ back, children }: { back?: () => void; children: React.ReactNode }) {
  return (
    <div className="mt-8 flex flex-wrap items-center justify-between gap-3">
      {back ? (
        <Button variant="ghost" onClick={back}>
          <ArrowLeft aria-hidden="true" />
          Back
        </Button>
      ) : (
        <span />
      )}
      {children}
    </div>
  );
}

function Point({ icon: Icon, title, children }: { icon: React.ComponentType<{ className?: string }>; title: string; children: React.ReactNode }) {
  return (
    <li className="flex gap-4">
      <span className="grid size-11 shrink-0 place-items-center rounded-md bg-primary-soft text-primary" aria-hidden="true">
        <Icon className="size-5" />
      </span>
      <div>
        <p className="font-semibold">{title}</p>
        <p className="text-fg-muted">{children}</p>
      </div>
    </li>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-4 py-3">
      <dt className="text-fg-muted">{label}</dt>
      <dd className="font-medium">{children}</dd>
    </div>
  );
}
