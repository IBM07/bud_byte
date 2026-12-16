import { Inbox, Sparkles } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Highlight } from "@/components/ui/highlight";
import { Card, Skeleton } from "@/components/ui/primitives";
import { getHome } from "@/lib/data";
import { formatTime, greeting } from "@/lib/format";

import { TodayTodos } from "./today-todos";
import { WhereWasI } from "./where-was-i";

export const metadata: Metadata = { title: "Today" };

export default function TodayPage() {
  return (
    <Suspense fallback={<TodaySkeleton />}>
      <TodayContent />
    </Suspense>
  );
}

async function TodayContent() {
  const home = await getHome();
  const { now } = home;
  const tz = home.user.timezone;
  const next = home.today
    .filter((c) => c.status === "open" && c.dueAt && new Date(c.dueAt).getTime() >= now)
    .sort((a, b) => (a.dueAt ?? "").localeCompare(b.dueAt ?? ""))[0];
  const openCount = home.today.filter((c) => c.status !== "done").length;

  return (
    <div className="flex flex-col gap-10">
      <header>
        <h1 className="text-[2.25rem] font-bold sm:text-[3rem]">
          {greeting(tz, now)}
          {home.user.name ? `, ${home.user.name}` : ""}.
        </h1>
        <p className="mt-2 text-[1.1875rem] text-fg-muted">
          {openCount === 0
            ? "Nothing left for today. Enjoy it."
            : `${openCount} ${openCount === 1 ? "thing" : "things"} today.`}
          {next?.dueAt && ` Next up: ${next.title}, at ${formatTime(next.dueAt, tz)}.`}
        </p>
      </header>

      {home.pendingApprovals > 0 && (
        <Link
          href="/approvals"
          className="flex min-h-14 items-center gap-3 rounded-lg border border-warning/30 bg-warning-soft px-4 py-3 font-medium text-fg transition-transform duration-(--duration-fast) active:scale-[0.99]"
        >
          <Inbox className="size-5 shrink-0 text-warning" aria-hidden="true" />
          <span className="flex-1">
            {home.pendingApprovals === 1
              ? "1 action is waiting for your OK"
              : `${home.pendingApprovals} actions are waiting for your OK`}
          </span>
          <span className="text-[0.9375rem] text-primary">Review</span>
        </Link>
      )}

      <WhereWasI episode={home.episode} now={now} />

      <TodayTodos initial={home.today} timeZone={tz} now={now} />

      {home.recentlyRemembered.length > 0 && (
        <section aria-labelledby="remembered">
          <div className="mb-3 flex items-baseline justify-between gap-4">
            <h2 id="remembered" className="text-[1.4375rem] font-bold">
              Just remembered
            </h2>
            <Link href="/memory" className="rounded-sm text-[0.9375rem] font-medium text-primary underline-offset-4 hover:underline">
              All memories
            </Link>
          </div>
          <ul className="grid gap-3 sm:grid-cols-3">
            {home.recentlyRemembered.map((m, i) => (
              <li key={m.id}>
                <Card className="h-full p-4 sm:p-5">
                  <Sparkles className="mb-2 size-4 text-primary" aria-hidden="true" />
                  <p className="text-[0.9375rem]">
                    {i === 0 ? <Highlight delay={0.6}>{m.content}</Highlight> : m.content}
                  </p>
                </Card>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function TodaySkeleton() {
  return (
    <div className="flex flex-col gap-10" aria-busy="true" aria-label="Loading today">
      <div>
        <Skeleton className="h-12 w-3/4 max-w-md" />
        <Skeleton className="mt-3 h-6 w-2/3 max-w-sm" />
      </div>
      <Skeleton className="h-80 w-full rounded-lg" />
      <div className="flex flex-col gap-4">
        <Skeleton className="h-7 w-48" />
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex items-center gap-3">
            <Skeleton className="size-7 rounded-full" />
            <Skeleton className="h-5 flex-1" />
          </div>
        ))}
      </div>
    </div>
  );
}
