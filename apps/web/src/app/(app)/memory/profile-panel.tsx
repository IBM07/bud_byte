"use client";

import { History, Pencil, Sparkles } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useId, useState } from "react";

import { LogoMark } from "@/components/shell/logo";
import { Button } from "@/components/ui/button";
import { DiffView } from "@/components/ui/diff-view";
import { Card } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { actions } from "@/lib/data/actions";
import type { Profile, ProfileRevision } from "@/lib/data/types";
import { formatRelative } from "@/lib/format";
import { duration, spring } from "@/lib/motion";

type Mode = "view" | "edit" | "review";

/**
 * The profile: BudByte's short summary of the user. BudByte can only *suggest* edits;
 * the user sees exactly what would change (a diff) and decides. The user's own edits
 * go through the same diff before saving, so nothing changes by surprise.
 */
export function ProfilePanel({
  initial,
  now,
  onProposalChange,
}: {
  initial: Profile;
  now: number;
  onProposalChange: (hasProposal: boolean) => void;
}) {
  const [profile, setProfile] = useState(initial);
  const [mode, setMode] = useState<Mode>("view");
  const [draft, setDraft] = useState(initial.markdown);
  const toast = useToast();
  const editorId = useId();

  const fail = (before: Profile) => {
    setProfile(before);
    onProposalChange(before.proposal !== null);
    toast({ title: "Couldn't save that change", description: "Check your connection and try again.", tone: "danger" });
  };

  const revision = (author: ProfileRevision["author"], summary: string, before: string, after: string): ProfileRevision => ({
    id: `rev_${Date.now()}`,
    at: new Date().toISOString(),
    author,
    summary,
    before,
    after,
  });

  const decide = async (decision: "accept" | "reject") => {
    const proposal = profile.proposal;
    if (!proposal) return;
    const before = profile;
    const next: Profile =
      decision === "accept"
        ? {
            ...profile,
            markdown: proposal.after,
            updatedAt: new Date().toISOString(),
            proposal: null,
            revisions: [revision("budbyte", "Accepted BudByte's suggestion", profile.markdown, proposal.after), ...profile.revisions],
          }
        : { ...profile, proposal: null };
    setProfile(next);
    setDraft(next.markdown);
    onProposalChange(false);
    const res = await actions.decideProfileProposal(proposal.id, decision);
    if (!res.ok) return fail(before);
    toast(
      decision === "accept"
        ? {
            title: "Profile updated",
            action: {
              label: "Undo",
              onClick: () => {
                setProfile(before);
                setDraft(before.markdown);
                onProposalChange(true);
              },
            },
          }
        : { title: "Kept your profile as it was", description: "BudByte won't suggest this again." },
    );
  };

  const saveDraft = async () => {
    const before = profile;
    const after = draft.trim();
    setProfile({
      ...profile,
      markdown: after,
      updatedAt: new Date().toISOString(),
      revisions: [revision("you", "You edited your profile", profile.markdown, after), ...profile.revisions],
    });
    setMode("view");
    const res = await actions.saveProfile(after);
    if (!res.ok) return fail(before);
    toast({
      title: "Profile saved",
      action: {
        label: "Undo",
        onClick: () => {
          setProfile(before);
          setDraft(before.markdown);
        },
      },
    });
  };

  const cancel = () => {
    setDraft(profile.markdown);
    setMode("view");
  };

  const changed = draft.trim() !== profile.markdown;

  return (
    <div className="flex flex-col gap-8">
      <AnimatePresence initial={false}>
        {profile.proposal && mode === "view" && (
          <motion.section
            key={profile.proposal.id}
            aria-labelledby="proposal-title"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8, transition: { duration: duration.fast } }}
            transition={spring.gentle}
          >
            <Card className="border-primary/40">
              <div className="flex items-start gap-3">
                <LogoMark className="mt-0.5 size-7 shrink-0" />
                <div className="min-w-0 flex-1">
                  <h2 id="proposal-title" className="text-[1.1875rem] font-bold">
                    BudByte suggests an update
                  </h2>
                  <p className="mt-1 text-fg-muted">{profile.proposal.reason}</p>
                </div>
              </div>
              <DiffView
                className="mt-4"
                label={`Suggested ${formatRelative(profile.proposal.createdAt, now)}`}
                before={profile.markdown}
                after={profile.proposal.after}
              />
              <div className="mt-4 flex flex-wrap gap-2">
                <Button onClick={() => void decide("accept")}>
                  <Sparkles aria-hidden="true" />
                  Accept change
                </Button>
                <Button variant="secondary" onClick={() => void decide("reject")}>
                  Keep as is
                </Button>
              </div>
            </Card>
          </motion.section>
        )}
      </AnimatePresence>

      <section aria-labelledby="profile-title">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 id="profile-title" className="text-[1.4375rem] font-bold">
              Your profile
            </h2>
            <p className="text-[0.9375rem] text-fg-muted">
              What BudByte reads before every reply. Updated {formatRelative(profile.updatedAt, now)}.
            </p>
          </div>
          {mode === "view" && (
            <Button variant="secondary" size="sm" onClick={() => setMode("edit")}>
              <Pencil aria-hidden="true" />
              Edit profile
            </Button>
          )}
        </div>

        {mode === "view" && (
          <Card>
            <ProfileDoc markdown={profile.markdown} />
          </Card>
        )}

        {mode === "edit" && (
          <Card className="flex flex-col gap-3">
            <label htmlFor={editorId} className="font-medium">
              Edit your profile
            </label>
            <p id={`${editorId}-hint`} className="-mt-2 text-[0.875rem] text-fg-muted">
              Plain text. Start a line with ## for a heading and - for a list item.
            </p>
            <textarea
              id={editorId}
              aria-describedby={`${editorId}-hint`}
              value={draft}
              autoFocus
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => e.key === "Escape" && cancel()}
              spellCheck
              className="min-h-64 w-full resize-y rounded-md border border-border bg-bg px-3 py-2.5 leading-relaxed outline-none transition-[border-color,box-shadow] duration-(--duration-fast) focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-primary/25 [field-sizing:content]"
            />
            <div className="flex flex-wrap gap-2">
              <Button disabled={!changed} onClick={() => setMode("review")}>
                Review changes
              </Button>
              <Button variant="ghost" onClick={cancel}>
                Cancel
              </Button>
            </div>
          </Card>
        )}

        {mode === "review" && (
          <Card className="flex flex-col gap-4">
            <p className="font-medium">Check your changes before saving.</p>
            <DiffView label="Your changes" before={profile.markdown} after={draft.trim()} />
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => void saveDraft()}>Save changes</Button>
              <Button variant="secondary" onClick={() => setMode("edit")}>
                Keep editing
              </Button>
              <Button variant="ghost" onClick={cancel}>
                Discard
              </Button>
            </div>
          </Card>
        )}
      </section>

      <section aria-labelledby="history-title">
        <h2 id="history-title" className="mb-3 flex items-center gap-2 text-[1.1875rem] font-bold">
          <History className="size-5 text-fg-muted" aria-hidden="true" />
          History
        </h2>
        <ul className="flex flex-col gap-2">
          <AnimatePresence initial={false}>
            {profile.revisions.map((r) => (
              <motion.li
                key={r.id}
                layout
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                transition={spring.gentle}
              >
                <details className="group rounded-md border border-border bg-surface">
                  <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-3 rounded-md px-4 py-2 marker:hidden [&::-webkit-details-marker]:hidden">
                    <span className="min-w-0">
                      <span className="font-medium">{r.summary}</span>
                      <span className="block text-[0.875rem] text-fg-muted">
                        {r.author === "you" ? "By you" : "By BudByte"}, {formatRelative(r.at, now)}
                      </span>
                    </span>
                    <span className="shrink-0 text-[0.875rem] font-medium text-primary">
                      <span className="group-open:hidden">Show changes</span>
                      <span className="hidden group-open:inline">Hide changes</span>
                    </span>
                  </summary>
                  <div className="px-4 pb-4">
                    <DiffView label="Changes" before={r.before} after={r.after} />
                  </div>
                </details>
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      </section>
    </div>
  );
}

/** Renders the profile's tiny markdown subset: ## headings, - list items, paragraphs. */
function ProfileDoc({ markdown }: { markdown: string }) {
  const blocks: React.ReactNode[] = [];
  let list: string[] = [];
  const flush = () => {
    if (list.length) {
      blocks.push(
        <ul key={`l${blocks.length}`} className="mt-2 flex list-disc flex-col gap-1 pl-5 marker:text-fg-muted">
          {list.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ul>,
      );
      list = [];
    }
  };
  for (const line of markdown.split("\n")) {
    if (line.startsWith("- ")) {
      list.push(line.slice(2));
      continue;
    }
    flush();
    if (line.startsWith("## ")) {
      blocks.push(
        <h3 key={`h${blocks.length}`} className="mt-5 text-[1.0625rem] font-bold first:mt-0">
          {line.slice(3)}
        </h3>,
      );
    } else if (line.trim()) {
      blocks.push(
        <p key={`p${blocks.length}`} className="mt-2">
          {line}
        </p>,
      );
    }
  }
  flush();
  return <div>{blocks}</div>;
}
