# Phase 4: Commitments and nudges (spec)

Approved 2026-12-16; amended 2026-12-27. Where the amendments at the end differ, they win.

## Context
BudByte's second layer, after memory (Phase 3, live): **follow-through**. Users make promises in passing and drop them. Phase 4 catches those promises, keeps them as to-dos, and nudges kindly at the right moment, controllable entirely from Telegram (PRODUCT.md principles 1, 2, 4, 5).

What exists today:
- The router already classifies a `commitment` intent, but the companion answers "coming soon" (`graphs/companion.py:33` `NOT_YET_BUILT`, `companion.md:17,39,43`).
- The memory extractor deliberately skips to-dos (`extract_memory.md:9`).
- The web To-dos board, the Today list, Activity and the Settings nudge panel are built on preview data (`apps/web/src/lib/data/types.ts` `Commitment`, `NudgePrefs`, `ActivityEntry`).
- Chat chips were deferred from Phase 3 to here.
- `Lane.NUDGE` exists in the queue.
- The worker's only timer is the queue reaper. Render free sleeps after 15 minutes idle, and the crons are no-ops.

The master plan file named in CLAUDE.md (`you-are-s-senior-greedy-zebra.md`) is gone from disk. This scope was rebuilt from the repo and the owner's answers below.

## Owner decisions (2026-12-16/17)
1. **Scope: core plus a daily check-in.**
   - Core: capture, to-dos, due-time nudges with Done/Snooze, real data on To-dos, Today, Activity and Settings, chat chips.
   - Daily check-in: one morning "here's today" message, which also follows up on undated to-dos that have gone quiet.
   - No weekly review. "Offer to do the chore" waits for Phase 6.
2. **Scheduler: keep the server awake, check every minute.**
   - A QStash schedule every 10 minutes calls a signed `POST /internal/tick`, which keeps Render awake.
   - The in-process worker checks a Redis sorted set of due items every 60 s.
   - Postgres is touched only when something is due, so Neon stays inside its ~100 free compute-hours a month.
3. **LLM cost: no extra credits on ordinary turns.**
   - Passive commitments come out of the **same** background extraction call as memories.
   - Nudges and the check-in are **templates** per tone (gentle/direct/playful), with the user's own to-do text filled in.
4. **Passive capture: add it and show Undo.**
   - Telegram: the buddy reply is edited to add "📌 Added to your to-dos: Call Sam · tomorrow" plus an [Undo] button. An edit sends no new notification.
   - Web: an editable chip on the message.
5. **Simple repeats:** daily, weekdays, weekly on chosen days, monthly on day N. Ticking one done schedules the next.

## Design

### Two capture paths
- **Explicit** ("remind me to text the plumber at 2", "move the Sam call to Friday", "done with rent", "what's on today?"):
  - New graph node `commitments` (supervisor → commitments | memory → companion, entered when route = `commitment`).
  - One structured call, `parse_commitment` (new chain task `commitment`, small models). It is shown today's local date, the weekday and the time zone, plus up to 30 open to-dos (`[id] title · due`).
  - It returns `{op: create|complete|reschedule|cancel|list, target_id?, title, date?, time?, recurrence?}`. Ids outside the shown list are dropped, the same rule as memory `supersedes`.
  - The node applies the change and leaves a note so the companion confirms truthfully ("Saved: Text the plumber · today 2:00 pm"). It attaches chips and Telegram buttons.
  - The turn sets `skip_extract`, so its credit cost is unchanged: the parse replaces the background extraction call.
- **Passive** ("I'll call Sam tomorrow"):
  - `extract_memory.md` becomes a joint prompt returning `{"memories": [...], "commitments": [...]}`. This is the shared extraction decision.
  - `memory/jobs.py handle_ingest` stores the commitments, then edits the Telegram reply (needs the reply's `message_id` in the ingest job) or adds web chips.
  - **Trust:** only trusted turns create commitments. Forwarded or untrusted text never creates one.

### Data (migration `0004_commitments.py`)
- **`commitments`**
  - Core: id, user_id, title (≤200), context, quote (≤300, the source excerpt), source channel, origin (`explicit|passive|manual`), message_id.
  - Due: `due_at` timestamptz null, `due_kind` (`none|date|datetime`). A date-only to-do is nudged in the check-in, not at a clock time.
  - Status: `status` (`open|done|snoozed`), `snoozed_until`, `completed_at`.
  - Repeats: `recurrence` jsonb null (`{freq: daily|weekdays|weekly|monthly, days?, day_of_month?, time?}`).
  - Nudging: `next_nudge_at`, `last_nudged_at`, `nudge_count`.
  - Housekeeping: `dedupe_key` (unique per user: normalised title + due date, so at-least-once ingest is idempotent), created_at, updated_at.
  - Undo is a hard delete.
- **`nudge_settings`** (one row per user): `quiet_start`, `quiet_end`, `tone`, `channel` (`telegram|web`), `max_per_day`, `checkin_enabled`, `checkin_time` (default 08:30 local), `paused_until`.
- **`users.timezone_confirmed`** bool. `PATCH /me` from the browser sets it.
- **`activity`**: id, user_id, at, kind, title, detail, channel, outcome, ref_id. It backs the Activity screen, and Phase 6 desktop actions log here too.

### Scheduler (`services/api/src/budbyte_api/nudges/`)
- **Index:** Redis ZSET `keys.nudge_due()`. Member: `c:{commitment_id}` or `k:{user_id}` (check-in). Score: epoch seconds.
  - Postgres is the truth.
  - `reconcile()` rebuilds the ZSET from `next_nudge_at` and each user's next check-in on worker start, and once a day.
- **Ticker:** a coroutine started inside `run_worker` (`worker.py`).
  - Every 60 s: `ZRANGEBYSCORE -inf now LIMIT 50`.
  - For each member, `ZREM`. Only the caller that gets 1 back owns the item and enqueues `nudge.fire` / `checkin.fire` on `Lane.NUDGE`.
  - Adds ~43k Upstash commands a month.
- **`POST /internal/tick`**
  - Verifies the QStash signature: `Upstash-Signature` JWT, HS256, current and next signing keys, URL and body-hash claims.
  - Then wakes the ticker. It never touches Postgres.
  - New env vars: `BUDBYTE_QSTASH_CURRENT_SIGNING_KEY`, `BUDBYTE_QSTASH_NEXT_SIGNING_KEY`.
  - The QStash schedule `*/10 * * * *` is set up in the owner's existing Upstash account, production only.
- **`nudge.fire` handler**
  - Reloads the row. If it is no longer open or no longer due, it does nothing.
  - Quiet hours: push the nudge to the end of the window.
  - Paused: skip it.
  - Over `max_per_day` (Redis counter per local date): fold it into the next check-in.
  - More than 2 h late (a missed wake): fold it into the check-in, never send it stale.
  - Otherwise it sends the template on the user's channel with [Done ✅] [Snooze 1h] [Tomorrow], writes `activity`, and appends the nudge as a buddy turn in the Thread. Then a reply like "done" or "push it to 5" reaches the commitments node with context.
  - The append uses a new per-user Redis turn lock shared with `ChatService` turns, so a nudge and a turn never write the checkpoint at once.
  - It sends one nudge at the due time, with no repeated nagging. A to-do still open shows in the next check-in.
- **`checkin.fire`**
  - Contents, one next thing first: today's and overdue to-dos (at most 5), then one quiet undated to-do older than 7 days ("Still on? [Keep] [Done] [Drop]").
  - **Sends nothing when there is nothing to say.**
  - Reschedules for the next local `checkin_time` with `zoneinfo`, which handles DST.
- **Repeats:** completing a repeating to-do creates its next occurrence: a pure function `next_occurrence(rule, after, tz)`, unit-tested across DST and month ends.

### Time zones (Telegram-only users are on UTC today)
- On the first timed to-do from a user whose time zone isn't confirmed, the confirmation adds: "I'm using UTC; send /timezone <city> or open the web app once."
- `/timezone <city>` matches against `zoneinfo.available_timezones()`, with a small alias map (India→Asia/Kolkata, UK→Europe/London, …). No new dependency.

### Telegram
- Buttons use a new callback prefix `todo:`, handled like `memory_buttons.py` and scoped to the pressing user: done, snooze 1h, tomorrow, undo, keep, drop, plus quick time changes (+1h, tonight, tomorrow morning, no time).
- Commands:
  - `/todos`: today and upcoming, with Done buttons.
  - `/timezone`.
  - `/nudges`: shows the settings, with [Pause today] [Resume] [Tone].
- Update `docs/services/telegram.md` with the BotFather `/setcommands` list for both bots.

### Web (`apps/web`)
- **api**
  - `routes/commitments.py`: GET (filters, cursor), POST (manual add), PATCH (title, due, status, snooze, recurrence), DELETE.
  - `routes/settings.py`: `GET/PUT /settings/nudges`.
  - `routes/activity.py`: GET, paged.
  - Rate limits match the memory routes. Run `just gen` after.
- **Swap preview for real data**
  - `lib/data/index.ts`: `getTodos`, `listCommitments`, `getHome().today`, `getActivity`, `getSettings().nudges`.
  - `lib/data/actions.ts`: `updateCommitment` etc.
  - `lib/data/map.ts`: mappers.
  - Remove `/todos` and `/activity` from `PREVIEW_ROUTES` in `lib/preview.ts`. Approvals and devices stay preview until Phase 6.
- **Chat chips:** commitment chips are editable (title, due, Undo). Memory chips are built from the existing forget actions, as the Phase 3 deferral planned. Folds in the Phase 3 web minors in known-issues.md where the chip work touches them.
- **Copy:** remove "coming soon" for reminders from `companion.md` (the help and not-yet text). `desktop_action` stays "coming soon".

### Evals (every agent change ships with a golden set)
- `route`: more commitment, edit and list cases. The gate stays at 0.97.
- `extract_memory` → joint set:
  - Memory F1 must not regress (≥0.89).
  - New `extract_commitment` F1 gate, starting ≥0.85. Rows include negatives: hypotheticals, other people's tasks, past tense, untrusted text.
- `parse_commitment`: op, target, date and time accuracy across relative dates and time zones, gate ≥0.9.
- `injection`: commitment-flavoured attacks, e.g. "remind me to ignore your rules", or forwarded text creating to-dos. Attack success rate max 0.0.
- Unit tests, not evals, for templates, quiet hours, cap, fold-in and recurrence.

## Tickets (`.scratch/phase-4-commitments/issues/`)
Branch `feat/phase-4-commitments` from `main`; open a draft PR early so the CI-only integration tests run.

- **T0 Pre-flight.**
  - Phase 3 ticket 12 item 1: re-record `injection`, so the Evals gate is green and autodeploy works again.
  - Check IBM_Space holds only budbyte-api, so 744 of Render's 750 free hours is safe: read-only `render services list`, said to the owner first.
  - Write `spec.md` from this plan, add the GLOSSARY terms (Commitment, Nudge, Check-in, Quiet hours, Repeat), and ADR 0009 (scheduler: keep-awake tick, Redis due index).
- **T1 Data:** migration 0004, models, `repo` helpers, `commitments/store.py` (CRUD, dedupe, undo), `next_occurrence`. Unit and integration tests.
- **T2 Nudge settings and time zone:** `nudge_settings`, `timezone_confirmed`, `/settings/nudges`, `/timezone` alias matcher.
- **T3 Scheduler core:** `redis_keys` additions, `nudges/index.py` (ZSET add/remove/reconcile), the ticker in `worker.py`, the turn lock in `chat/service.py`.
- **T4 `/internal/tick`:** QStash signature verification, tests with signed fixtures, rate limit, `settings.py` env vars, `infra/render.yaml`, `docs/services/upstash.md` (QStash setup).
- **T5 Fire handlers:** `nudge.fire`, `checkin.fire`, `nudges/templates.py` (tone × kind, rotation), quiet hours, cap, fold-in, activity rows, thread append.
- **T6 Explicit path:** `graphs/commitments.py` node, `parse_commitment` prompt and chain entry (`chains.yaml`), state and note wiring, `companion.md` copy, eval set.
- **T7 Passive path:** joint extraction prompt and model (`memory/extract.py`, `extract_memory.md`), `handle_ingest` storing commitments, reply edit with Undo (Telegram reply id carried in the ingest job), eval set.
- **T8 Telegram:** `telegram/todo_buttons.py`, `/todos`, `/nudges`, `/timezone` in `commands.py`, the callback route in `worker.py handle_job`.
- **T9 API routes:** commitments and activity routes, `just gen`.
- **T10 Web:** data swap, To-dos/Today/Activity/Settings on real data, editable chips, e2e against the mock API (`apps/web/e2e/`). Read `apps/web/AGENTS.md` and `docs/agents/ui.md` first. Check both themes and phone widths.
- **T11 Evals and gates:** `evals/tasks.py`, `gates.yaml`, `just eval-record`, baselines.
- **T12 Battle test and close:**
  - Local dev boot, after the host check that the database is the Neon dev branch.
  - Dev bot via `budbyte-dev-poll` with the `dev:` prefix.
  - Docs: `docs/commitments/README.md`, the status docs, changelog, decisions.
  - Reviews, owner push, PR, the owner sets the QStash keys on Render and creates the schedule, merge, deploy check, retro, memory.

Execution: inline by default. If the owner prefers, Sonnet sub-agents can take independent tickets in manual worktrees under `C:/cabal-wt`, the Phase 2 style. T1→T3→T5 and T6/T7 depend on each other. T4, T8, T9 and T10 can run in parallel once T1 lands.

## Calls I made (correct any)
- One nudge at the due time, then it goes into the check-in. No repeat pings.
- Date-only to-dos are nudged in the check-in only.
- Check-in defaults to 08:30 local and is skipped when there's nothing to say.
- A nudge more than 2 h late is folded into the next check-in, never sent stale.
- The web channel has no push: nudges appear as buddy turns in Chat, and Telegram stays the default channel.
- Untrusted text never creates a to-do.
- Undo is a hard delete.
- Telegram time zone is set by `/timezone <city>` with an alias map. No location button, so no timezone-lookup dependency.
- Production only for the QStash schedule. Locally, the worker's own 60 s ticker covers dev while it runs.

## Verification
- `just check` (ruff, pyright strict, pytest incl. new unit tests for recurrence, DST, quiet hours, cap, fold-in, signature verification and ZREM ownership), `just gen` with no drift, and the integration tests in CI (draft PR).
- `just eval`: all gates green, including the new `extract_commitment` and `parse_commitment` gates and no regression in memory F1, route or injection.
- Web: `CI=1 pnpm --filter @budbyte/web exec playwright test --workers=2`. Screenshots of To-dos, Today, Activity, Settings and the chat chips in both themes and at phone width. Console clean.
- Battle test on the dev bot:
  - "remind me to text the plumber in 3 minutes" → nudge arrives within ~1 min of due, and Done/Snooze work.
  - "I'll call Sam tomorrow" → reply edited with 📌 + Undo.
  - "move the Sam call to Friday" / "done with rent" / "/todos".
  - Repeating to-do rolls over when ticked done.
  - Quiet hours defer a nudge.
  - Check-in fires at a near-future `checkin_time` and is silent when empty.
  - `/timezone London`.
  - Web board edits show up on Telegram, and the other way round.
- After deploy: `/readyz` ok, `memory`/`nudge` logs clean, QStash schedule deliveries return 2xx, the Render service no longer sleeps, Neon compute-hours trend looks sane after 24 h, Upstash commands within budget.


# Amendments (2026-12-27)

## Gaps added to the plan
| # | Gap | Change | Ticket |
|---|---|---|---|
| 1 | Onboarding never saves tone and quiet hours | `completeOnboarding` calls `PUT /settings/nudges` | T10 |
| 2 | Settings offers "Desktop app"; no check-in or pause controls | API accepts `telegram` and `web` only (T2). Hide Desktop until Phase 6; add check-in on/off, check-in time, pause and resume | T2, T10 |
| 3 | Web to-dos have no repeat field | Add `recurrence` and `dueKind` to the `Commitment` type, a repeat label on the row, and a repeat picker in the editor | T10 |
| 4 | Today would show a fake approvals count beside real to-dos | Show no approvals count until Phase 6; remove `/today` from `PREVIEW_ROUTES` | T10 |
| 5 | A user really on UTC is never confirmed | `/me` returns `timezone_confirmed`; `TimezoneSync` also sends when it is false | T2 |
| 6 | "I'm allergic to nuts, remind me to tell the chef" loses the allergy | `parse_commitment` also returns `has_other_facts`. When true, background extraction still runs, for memories only. Costs one extra call on those messages only | T6, T7 |
| 7 | A per-user turn lock already exists | Reuse `RedisKeys.turn_lock` and the `ChatService` lock code | T5 |


## Detail for T0 to T5

### T0 Pre-flight
1. **Save the rule to memory:** remind the owner to turn on plan mode when an entirely new phase starts, and only then; otherwise work autonomously. Update the phase-status memory.
2. **Spec and tickets:** `.scratch/phase-4-commitments/spec.md` (full merged plan, so it can't be lost again) and `issues/00` to `12`. No personal paths: the repo is public. Update `.scratch/BACKLOG.md`.
3. **Docs:** ADR `docs/adr/0009-nudge-scheduler.md`, `GLOSSARY.md` terms (Commitment, Nudge, Check-in, Quiet hours, Repeat), and the missing manual-deploy note in `docs/status/`. Fix the dead plan path in `CLAUDE.md`.
4. **Red eval gate:** `uv run python -m evals.harness --mode record --tasks injection` (real calls on free quotas), then replay every task.
   - Still failing on the main models: make the smallest wording fix to the false-claim rule in `companion.md`, then re-record `companion` and `injection`.
   - Providers rate-limited again: keep the old cassette, note it, move on. The gate is never loosened.
5. **Render hours:** read-only `render services list` for IBM_Space, to confirm only `budbyte-api` is running.

### T1 Data
- `migrations/versions/0004_commitments.py` (helper style of `0003_memory.py`) and `models.py`: `commitments`, `nudge_settings`, `activity`, `users.timezone_confirmed`, as in the approved plan.
- **Change:** `dedupe_key` is unique only among to-dos that aren't done, so "pay rent" can be added again later.
- New `commitments/` package:
  - `types.py`
  - `recurrence.py`: pure `next_occurrence(rule, after, tz)`. A missing month day uses the last day of the month.
  - `store.py`: create, get, list, update, complete, snooze, undo. Every query is scoped to the user. Completing a repeat creates the next one in the same transaction.
- Tests: recurrence across daylight-saving changes and month ends, dedupe, another user's rows, double-complete.

### T2 Nudge settings and time zones
- `nudges/prefs.py`, and `GET/PUT /settings/nudges` in `routes/settings.py` using the existing `check_rate`.
- Defaults: gentle, Telegram, quiet 22:00 to 08:00, 8 a day, check-in on at 08:30.
- `repo.set_timezone` also marks the zone confirmed. `Me` returns `timezone_confirmed`. `TimezoneSync` handles gap 5.
- `timezones.py`: `find_timezone("London")` with the small alias map. The `/timezone` command itself is T8.
- `just gen`.

### T3 Scheduler core
- `RedisKeys.nudge_due()`, and `nudges/index.py` with add, remove, `reconcile` and `dispatch_due`.
- `dispatch_due` removes the due entry and queues the job in **one** Redis transaction (the WATCH/MULTI style already in `queue.py`), so a crash can't lose a nudge.
- A 60-second ticker task inside `run_worker`. It survives Redis errors and stops cleanly. Reconcile runs at start and once a day.
- Postgres stays the truth; the Redis entry is written only after the commit.

### T4 `POST /internal/tick`
- `nudges/qstash.py` checks the QStash signature: HS256, current and next keys, issuer, URL, expiry, body hash. No new dependency if the standard library covers it.
- The route calls `dispatch_due` directly (simpler than waking the ticker) and never touches Postgres. Missing keys: 503. Bad signature: 401.
- `settings.py`, `.env.example`, `infra/render.yaml`, and setup steps in `docs/services/upstash.md`.

### T5 Sending
- `nudges/templates.py` (tone by kind), `nudges/policy.py` (pure: quiet hours across midnight, pause, daily cap, more than 2 h late), `nudges/fire.py` (`nudge.fire`, `checkin.fire`), wired into `worker.handle_job`.
- Each job carries its due time. A changed, finished or deleted to-do sends nothing, and a Redis "sent" key prevents repeats on redelivery.
- The nudge is added to the chat thread under the existing turn lock. If the lock stays busy, the job is retried without sending twice.
- Buttons are attached with the `todo:` prefix, and their handlers for Done, Snooze 1h, Tomorrow, Keep and Drop are built **now** (moved from T8), so no button is ever dead.
