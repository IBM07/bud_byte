# Project status (start here)

Each file covers one thing. Claude updates them after every increment, so they always match the code.

## One home per fact
Every fact lives in exactly one file; other files **link** to it instead of repeating it, so a change is a one-file edit.

| Fact | Its home |
|---|---|
| A service's setup: URLs, IDs, region, env var names, verification, what's still to configure | `docs/services/<service>.md` (one-line status in `docs/services/README.md`) |
| Unfinished work, and how to pick it up | `docs/open-work/` |
| Whether a phase is done, item by item | `phase-<n>-audit.md` (one line per phase in `current-phase.md`) |
| Why we chose something | `decisions.md` (long-term ones also in `docs/adr/`) |
| What landed when | `changelog.md` |
| Rules for working in the repo | `CLAUDE.md` (pointers only) |

Dated records (`deploy-log-*.md`, `docs/retros/`) are snapshots: they are not updated afterwards.

| File | Answers |
|---|---|
| [current-phase.md](current-phase.md) | Which phase are we on, and how far along is it? |
| [phase-1-audit.md](phase-1-audit.md) | Was every Phase 1 item done? (item by item, with evidence) |
| [urgent.md](urgent.md) | What needs attention first? |
| [blocked-on-user.md](blocked-on-user.md) | What only you can do (accounts, keys, clicks)? |
| [../open-work/](../open-work/README.md) | **What is unfinished, skipped or waiting? Read first in a new chat** |
| [next-up.md](next-up.md) | What gets built next, in order? |
| [skipped-and-deferred.md](skipped-and-deferred.md) | What was skipped or postponed on purpose, and why? |
| [decisions.md](decisions.md) | Decisions made along the way (with dates) |
| [known-issues.md](known-issues.md) | Bugs, false positives and rough edges we know about |
| [changelog.md](changelog.md) | What landed, increment by increment |
| [deploy-log-2026-11-29.md](deploy-log-2026-11-29.md) | Everything done to get the backend live (inputs, PRs, decisions, Render, gotchas) |
| [deploy-log-2026-12-12.md](deploy-log-2026-12-12.md) | How Phase 2 went live (outage, fix, checks) |
| [../services/](../services/README.md) | One file per external service: what we set up, non-secret details, how we verified it |

Detailed tickets live in `.scratch/<phase>/issues/` (one file each). The feature index is `.scratch/BACKLOG.md`. The full plan is in `docs/` plus the approved plan file (see `CLAUDE.md`).

Last updated: 2026-12-13 (Phase 3 memory docs)
