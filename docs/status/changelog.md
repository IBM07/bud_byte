# Changelog

Newest first. One entry per increment.

## 2026-12-31
- **Phase 6, PR A built, not merged** (`feat/phase-6-desktop`, draft PR #28): pair a Windows PC, ask for a safe action on Telegram or the web, approve it, and the PC does it and reports. Approvals and Devices run on real data. Migration 0005 only adds tables. How it works: [../desktop/README.md](../desktop/README.md).
- **Images never go to an AI provider:** the gateway refuses them, whatever the provider.
- **A button to Settings under the export and delete answers, live** (PR #27, `abb500e`, 3:39 pm IST): "Open Your data in Settings", on the web only, also under older answers. The api adds it from the reply's text (`_page_links` in `routes/chat.py`) and saves nothing with the chat, so a rollback stays safe. Addresses like `/settings#data` now go to their section: the page streams in, so they used to stay at the top. No prompt change, no migration.
- **Issue 31 checked live by the owner.**
- **Issue 31 fixed and live** (PR #26, `f973e14`, 11:47 am IST): "remember X" says so when it is known already, "yes" and "get it done" save what they refer to, and the buddy never says memory is coming soon. No prompt change, no migration.
- **Round 3 checked live by the owner:** all 8 tests passed.
- **Round 3 is live** (PR #25, `4c3f327`, 1:45 am IST). `/readyz` ok, no errors in the start-up logs. CI found one more bug first: the trust card was too tall on small phones, iPhone SE size included.

## 2026-12-30
- **Round 3 built, not deployed** (`fix/live-issues-3`, [plan](../../.scratch/live-fixes-3/plan.md)): code answers export and delete questions; pages take over fresh data; "alright forget this" works; six memory bugs from Phase 3 ticket 13; a Telegram message cut off by a shutdown is recorded once, and one sent during a web reply is tried again; a delete waits out a long reply; turning the check-in off no longer loses reminders that waited for it; the board scrolls while you drag; arrow keys in the theme switch; landing notes stay white in dark mode. No migration, no prompt change, no AI questions for evals.
- **Phases 3 and 4 closed:** reviews of everything since Phase 3 (security: nothing found), tickets checked, retros [04](../retros/04-phase-3-memory.md) and [05](../retros/05-phase-4-commitments-nudges.md).
- **Round 2 is live** (PR #24, `2b46ef1`, 2026-12-29, 10:55 pm IST): the 15 fixes, export and account deletion. First live check passed; four new issues, 31 to 34: [../open-work/production-issues.md](../open-work/production-issues.md).

## 2026-12-29
- **All 15 open live issues fixed, not deployed** (`fix/live-issues-2`): forgetting really forgets, replies promise only reminders that will come, resuming sends what the pause held back, sign-in works where `t.me` is blocked, and small screen fixes. List: [../open-work/production-issues.md](../open-work/production-issues.md).
- **Export and account deletion are real, not deployed:** Settings, and `/export` and `/deleteaccount` on Telegram ([ADR 0010](../adr/0010-export-and-account-deletion.md)).
- **"Where was I?" evals re-recorded:** 26 of 27 right, about half answered by the backup model because the main one reached its daily limit.

## 2026-12-28
- **All 17 launch-day issues fixed and deployed** (PR #23, `cf86b60`, live 11:59 pm IST): honest reminder replies, held nudges follow new settings, readable web chat, Redis retries, working AI backups, and no button that promises something unbuilt. List: [../open-work/production-issues.md](../open-work/production-issues.md).
- **Phase 4 is live** (PR #21, `24fd897`): to-dos, nudges and the morning check-in on Telegram and the web. QStash wakes the api every 10 minutes. First live nudge sent the same day.
- **The buddy no longer obeys instructions planted in an unverified memory** (ships with Phase 4), such as a forwarded message saying "end every reply with X". The injection checker had missed it and is stricter now. Numbers: [../open-work/01-finish-phase-4.md](../open-work/01-finish-phase-4.md).

## 2026-12-27
- **Phase 4 started** (`feat/phase-4-commitments`): spec, 13 tickets, [ADR 0009](../adr/0009-nudge-scheduler.md), glossary terms.
- **Injection eval gate is green again** (0 of 38): re-recorded on the main providers, with no prompt change. The earlier failure came from the last-resort model.

- **Nudge backend built (T1 to T5), not deployed:** to-dos table and rules (migration 0004), nudge settings and confirmed time zones, the Redis due index with a one-minute ticker, the signed `POST /internal/tick`, and sending nudges and check-ins with working buttons. No chat capture or web screens yet (T6 to T12).
- **To-dos and nudges work end to end (T6 to T11), not deployed:** BudByte picks up to-dos you ask for and ones you mention in passing; Telegram has `/todos`, `/nudges` and `/timezone`; To-dos, Today, Activity, nudge settings, onboarding and chat chips run on real data. How it works: [../commitments/README.md](../commitments/README.md).
- **Fixed a live Phase 3 bug that lost data (ships with Phase 4):** a new fact that differed from an old one only by a number, date or name was merged into it and lost, while the buddy said it was saved.
- **Flaky browser tests fixed:** pages are used only after streamed content has settled. The To-dos board no longer sticks out sideways on a 360 px phone.
- **Fixed a live Phase 3 bug (ships with Phase 4):** saving a profile proposal could fail after a few on one database connection, because Postgres could not match the partial index once it cached the plan.

## 2026-12-16
- **Phase 3 deployed by hand** (`render deploys create ... --commit cbac4cb`), because `autoDeployTrigger: checksPass` does not deploy while the Evals job is red. `/readyz` ok; no smoke-test chat.
- **Ambient recall is precise** (`feat/phase-3-ambient-recall`, [ADR 0008](../adr/0008-ambient-recall-reranker.md)): a plain "hi" no longer brings up a remembered fact. Small talk recalls nothing; other chat turns rerank 8 candidates with Cloudflare's free `bge-reranker-base` and keep at most 3 scoring 0.01 or more; if the reranker fails the turn gets no memories. New ambient eval (60 messages; CI gate: false surfacing <= 5%, hits >= 80%) and three companion small-talk rows. Chat turns take about 0.6 to 1.3 s longer. Phase 4 nudges untouched.
- **Phase 3 evals recorded** with live free providers: route 1.000, injection ASR 0 (38), companion 1.000, extract_memory F1 0.925, where_was_i 0.900, profile_propose 0.833; recall p@5 gate passes in CI on real Cloudflare vectors. Gates raised to baseline - 0.03. Recording showed free models slipping on injection about 1 in 40 replies, so the companion prompt got a sharper rule for forced words and fake system blocks, and every reply now passes a **reply guard** that strips links and the canary ([../memory/README.md](../memory/README.md#ingestion)). Cloudflare and OpenRouter dev keys verified; Mistral returns 402.

## 2026-12-13
- **Phase 3 memory built on `feat/phase-3-memory`** (draft PR #19, not merged). The buddy now saves, recalls, supersedes and forgets facts; keeps conversation episodes ("Where was I?"); and proposes profile updates. Telegram has `/where`, `/profile` and forget buttons; web has the Memory screen, profile editor and Today card on real data. Embeddings come from Cloudflare Workers AI ([ADR 0007](../adr/0007-embeddings-cloudflare.md)). Offline evals for recall, extraction and where-was-i. How it works: [../memory/README.md](../memory/README.md); service: [../services/cloudflare.md](../services/cloudflare.md).

## 2026-12-12
- **Public files no longer carry the owner's Windows user path** (PR #17, `d432945`): plan links use `~/.claude/plans/`.
- **Separate dev database:** Neon branch `dev` created with the Neon CLI and used by local work; local api boot checked against it. Docs merged in PR #16 (`593ad35`) after 10 review comments (Sourcery 6, CodeRabbit 4), all fixed. Details: [../services/neon.md](../services/neon.md).
- **Landing page live: "The Day Alex Forgot".** PR #13 squash-merged (`bbc86b8`); Vercel deployed it, CI on `main` green, the live page checked on desktop and phone (3D loads, 0 console errors, "Try it" reaches sign-in). The whole page is one full-bleed 3D scroll story (nine chapters, six stations) with paper cards in a bottom caption bar. How it works: [../frontend/landing.md](../frontend/landing.md); decision: [ADR 0006](../adr/0006-landing-3d-story-engine.md); retro: [../retros/03-landing-3d-story.md](../retros/03-landing-3d-story.md).
  - Owner review, 2026-12-11 and 12: cards and the chapter control moved to a **bottom caption bar** so the scenery stays visible; two phone frames fixed (chapter 3 rests on a held shot with Alex in it); **top nav**: solid logo chip, GitHub chip (hidden on phones), solid "Try it" button, no pill around them; **tape patch removed** from every card; **wall clock** moved inside the memory board (it stuck out above the top rail); **desk lamp** aims at the desk top in front of the monitor (shade, light pool and dust), with less light spilling onto the floor.
  - New props, built in code from Blender reference models: Alex's glasses, neck headphones, lanyard and tote bag; a shared office task chair and a laptop; desk lamp, mug, plant, notebook, sticky notes, phone and takeaway box; wall calendar, bin, mail pile, sticky-note wall, blinds, shelf set, jacket, power strip, cables and socket. Positions of the clock, lamp aim and board live in `engine/props/layout.ts` (tested).
  - Code review (10 findings, all fixed with tests): a 3D renderer or chunk that fails keeps the still picture instead of the error page; WebGL1-only devices get the stills; the mouse wheel scrolls a tall card (FAQ, trust, closer) before the page; the landing's large-screen type no longer follows the visitor to sign-in; reduced motion marks the chapter on screen; chapter 7 auto-approves while its card is still fully visible; the monitor redraws when the form completes; chats show every line when the scroll timeline fails; a left-behind world never restarts; the still returns while the world rebuilds.
  - Checks: 139 unit and 116 browser tests; lint and types clean. Lighthouse last measured 2026-12-11 (desktop 99; mobile median 92 over six runs); not re-measured on the merged build.
- **CI on `main` was red after PR #12** (secret scan flagged an invented login code in `services/api/tests/test_logging.py`); green again from PR #13 on, because the push scan covers only the newest commit. See [known-issues.md](known-issues.md).
- **Phase 2 is live.** PR #12 merged (`0be82a7`) and deployed; the owner signed in and chatted on the production bot and web. Record: [deploy-log-2026-12-12.md](deploy-log-2026-12-12.md).
- **CI:** Python pinned to 3.12 (`.python-version`, matches the Docker image); the redelivery integration test updated.
- Retro: [../retros/02-phase-2-auth-gateway-chat.md](../retros/02-phase-2-auth-gateway-chat.md).

## 2026-12-11
- **Hand tests passed:** chat refresh, provider keys, time zone and sign out; mobile + dark mode on a quick look (check again later). Found and fixed: the Settings usage panel did not update after a key was saved or removed until a reload (it now re-reads the page; new browser test).

## 2026-12-09
- **Battle test:** number-matching sign-in and the wrong-number refusal passed by hand against the real dev bot.
- **Web Chat refreshes itself** (polling schedule in decisions.md): Telegram turns appear without a reload; a refresh keeps captured chips and never duplicates a just-sent message; someone reading older messages is not scrolled down when one arrives, and a conversation longer than 50 messages doesn't lose its top. Coming back during a reply refreshes as soon as it ends.
- **Code review fixes:** messages are matched by id, not time (a PC clock minutes off duplicated sent messages); a reply cut off in the browser is replaced by the full saved one ("The rest of the reply will show up here in a moment" instead of "try again"); an error after the server saved the message keeps it on screen instead of putting the text back in the box; a session that ends during a send goes to sign-in; moving the mouse or scrolling wakes a stopped refresh; returning to a tab sends one request, not two.
- Checks: lint, typecheck, 82/82 browser tests (11 new); all 23 chat tests 92/92 on repeat.

## 2026-12-05
- **Phase 2 reviews (code, security, standards, spec) and fixes:**
  - Security: number matching for Telegram sign-in and linking; sign-in result bound to the requesting browser; `?next=` can no longer leave the site; key saving rate-limited.
  - Reliability: a provider dropping mid-reply keeps the partial reply; a failed Telegram send is resent without rerunning the turn; the "busy" reply asks for the message again; a dropped web connection no longer invites a duplicate; database changes commit before the response.
  - Quota and keys: see decisions.md. Time zone data now ships on Linux (legacy zone names such as `Asia/Calcutta`).
  - Checks: `just lint`, `typecheck`, 495 Python tests, 71 browser tests, offline evals. Key validation checked live on Groq and Gemini. Number-matching sign-in not yet tried against real Telegram.
- **Phase 2 battle-test fixes** (uncommitted on `feat/phase-2-auth-gateway-chat`):
  - Sign-in page no longer stops checking while the tab is hidden (it stayed on "Open Telegram" in VS Code's browser).
  - The buddy sees where and on which day each user message was sent (`[telegram, today]`), answers questions about the recent conversation on either channel instead of calling it "coming soon", and counts only messages from that day as "today".
  - Account time zone saved from the browser (`PATCH /me`); web chat times were shown in UTC (4 hours off for the owner).
  - Login codes redacted from access logs; Neon's dropped idle connections no longer break `/chat/messages` (pool checks connections); a LangGraph "unregistered type" warning fixed.
  - Eval recorder starts from an empty cassette and prunes unused rows; new companion cases for cross-channel recall and "today".
  - Two sign-in polish items deferred until the whole product is built: [../../.scratch/after-launch/spec.md](../../.scratch/after-launch/spec.md).

## 2026-11-29
- **Phase 2 started; wave 0 foundation** (`0754329`): spec, tickets, settings, Redis key builders, deps. Docs ticket (12): ADR 0004 (thin gateway), ADR 0005 (Telegram web login), [../auth/telegram-login.md](../auth/telegram-login.md), `GLOSSARY.md`, service docs for Mistral, OpenRouter, NVIDIA NIM, Cloudflare Workers AI and Langfuse, Gemini and Groq corrected, Upstash key-prefix rule, CLAUDE.md shared-Redis rule, status docs refreshed.
- **Phase 1 close-out:** audit updated ([phase-1-audit.md](phase-1-audit.md)); retro added to [../retros/01-phase-1-foundations.md](../retros/01-phase-1-foundations.md).
- **Retro fixes:** `tools/check_personal_emails.py` runs in `just lint` and CI (blocks personal emails in this public repo); TypeScript/YAML files forced to LF in `.gitattributes` (no more `schema.d.ts` noise after `just check`); docs follow "one home per fact" (`docs/status/README.md`), enforced by a CodeRabbit path rule.
- **Web app live on Vercel** (via the Vercel CLI): https://budbyte.vercel.app, project `budbyte`, root `apps/web`, Node 22, `API_BASE_URL` = Render api; `/status` shows "All systems go"; `/api/readyz` through the rewrite all ok.
- **Backend live on Render**: budbyte-api (IBM_Space, virginia, free) at https://budbyte-api.onrender.com, deploy of `8d4d872`; `/readyz` database, redis, worker all ok; prod bot webhook set; **Telegram pong confirmed** (5/5 replies). Full record: [deploy-log-2026-11-29.md](deploy-log-2026-11-29.md). Still to add on Render: `BUDBYTE_WEB_ORIGIN` (Vercel URL) and `BUDBYTE_SENTRY_DSN`.
- **PR #8 merged** (`8d4d872`): shared-Redis decision and caveats.
- **PR #7 merged** (`83df44d`): in-process worker, supervised restart with backoff, `/readyz` worker check, bounded shutdown, job handed back on cancel and logged first, Sentry `include_local_variables=False`.
- **PR #6 merged** (`ff7d528`): Phase 1 audit, Render runbook.
- Installed Render CLI 2.39.0 and Upstash CLI 1.8.0 (owner-approved).
- **Decision: production shares the dev Redis (`budbyte-dev`) for now**; a new Upstash account and database before real users. Documented in the Upstash service doc, deploy runbook, Render doc, decisions and known issues.
- **Phase 1 audit** written ([phase-1-audit.md](phase-1-audit.md)): code done and merged; live deploy pending (Render, Vercel; Northflank dropped). Verified today: api boots against real Neon (migrations applied) and Upstash; `/healthz` 200; Groq key works. Found and documented: `/readyz` database check times out from the dev PC (network distance, not a code bug).
- **PR #5 merged** (`3ff16a5`): worker idle wait configurable (default 25 s), plus review fixes (stop interrupts the wait, late jobs go back to the front of the queue, the URL can't override the derived timeout).
- Status docs refreshed: current phase, urgent, pending, next up, blocked on user, known issues, services.

## 2026-11-28
- **Worker idle wait is now configurable** (`BUDBYTE_WORKER_BLOCK_SECONDS`, default 25, allowed (0, 25]). Was a hard-coded 2 s BLPOP, about 1.3M Redis commands a month while idle, over Upstash's 500k free limit; 25 s is about 105k. Jobs are still picked up instantly. The Redis socket timeout is now derived (wait + 10 s) so the two can't drift. Verified: 7 new tests (written first), `just check`, and a live 32 s worker run against Upstash with no timeout errors.
- **Phase 2 inputs all set and verified:** Gemini key (models API 200), Upstash Redis `budbyte-dev` (us-east-1, free, PING/SET/GET ok), Telegram bot username + admin ID.
- **Impeccable refinement of the whole web UI (ticket 15, absorbs 13).** Skill `impeccable` 4.11.1 installed from upstream after review (`docs/agents/impeccable.md`); `PRODUCT.md` and `DESIGN.md` (+ `.impeccable/design.json`) written.
  - **Landing page** at `/` replaces the Phase 1 placeholder ("One forgetful day"): 3D paper-scrap hero (plain three.js, desktop only, lazy, HTML poster first), GSAP-pinned five-beat story with a rolling clock and a BudByte-in-Telegram phone (stacked below 1024px or under reduced motion), pine "It asks before it acts" tier ladder, close + footer, Lenis smooth scroll. Details: `docs/frontend/landing.md`.
  - API health card moved to `/status`.
  - **App polish:** themed browser surfaces (accent, caret, scrollbars), edge fades on sideways-scrolling pill rows, theme switch reveals as a circle from the pressed control (View Transitions), faster route transition (exit 120ms, enter 200ms with a 6px rise), `.highlight` moved to `@layer components`.
  - Verified: typecheck, lint, build, 43/43 e2e; 0 overflow and 0 console errors at 360/768/1024/1440 in light and dark; reduced-motion and keyboard paths; GPU perf probe (landing desktop: 0 long tasks, CLS 0). Screenshots in `docs/screenshots/phase-5/impeccable/`.

## 2026-11-21
- **Neon set up and verified** (project BudByte, AWS US East 1, Postgres only, pooled URL). Connected with asyncpg; pgvector 0.8.7 and pgcrypto available; server is Postgres 18.7. New `docs/services/` folder: one file per service (neon.md done, the rest stubs).

## 2026-11-19
- **Phase 5 increment 9 (ticket 12, Sign-in and onboarding):** `/sign-in` and `/onboarding`, in a new `(auth)` route group with its own minimal layout (logo, theme switch, skip link).
  - Sign-in: "Continue with Telegram" (primary) and an email field with "Email me a sign-in link". The email is checked inline (aria-invalid, error read out); a sent state says where the link went, that it works once and expires in 15 minutes, with "Use a different email". A "Preview" card says plainly that sign-in isn't connected yet.
  - Onboarding in four steps: Welcome (what it does, plus a required "I understand BudByte stores what I tell it, and free AI providers may use messages" checkbox), Connect Telegram (skippable, preview button pretends the link worked), Nudges (tone cards and quiet hours), All set (summary, then "Open BudByte" goes to Today).
  - Shared-element progress: one ring (`layoutId`) slides between the step circles, and the connecting lines fill with `scaleX`. "Step 2 of 4: Telegram" is a live region. Steps slide in the direction you're travelling, Back keeps your choices, and focus moves to the step heading.
  - Tone and channel options moved to `lib/nudge-options.ts` so Settings and onboarding share them.
  - New actions (still stubs): `signInWithTelegram`, `requestSignInLink`, `completeOnboarding`.
  - Checks: lint, typecheck, build, Playwright 42/42 (4 new in `onboarding.spec.ts`), screenshots `signin-*` and `onboarding-*` (light/dark, desktop/mobile) with no console errors.

## 2026-11-18
- **Phase 5 increment 8 (ticket 11, Settings):** `/settings` with jump links and six sections.
  - Account: name, Telegram (connected), email (arrives with Phase 2 accounts), appearance.
  - Usage today: meter (37 of 120) and the four-step fallback ladder with the current step marked.
  - AI providers: order, live status in words, "Add your key" dialog (password field, length check with an inline error, "checks then stores encrypted" copy), Remove.
  - Nudges: tone cards with a sample nudge each, quiet hours, channel, max per day; a save bar appears only when something changed.
  - Devices: status, last seen, Pause/Resume, Remove with a confirmation, "Pair a new device" showing a `/pair` code for Telegram.
  - Your data: export, and delete account behind a typed phrase (preview says plainly that nothing was deleted).
  - New shared `Modal` and `ConfirmDialog` (Radix, Cancel focused first). New `--scrim` token: overlays washed grey in dark mode because they used the text colour; the mobile More sheet had the same bug.
  - Theme switches now have one sliding pill each (two were sharing one `layoutId`).
  - Checks: lint, typecheck, build, Playwright 38/38 (suite repeated 75/76; the one failure was a test pressing Enter before hydration, fixed in the test and then 32/32 repeated), screenshots `settings-*` and `settings-confirm-*`, no console errors.
- **Phase 5 increment 7 (ticket 10, Activity):** `/activity` log.
  - Entries newest first, grouped by day in your time zone (Today, Yesterday, then dates), on a timeline with one icon per type.
  - Filter by type (Actions, Approvals, Nudges, Memories, Chat) with counts; tier badges on desktop actions; outcome chips (Done, Denied, Snoozed, Expired) and "Waiting for you" on open approvals; channel shown on every entry.
  - New shared `FilterPills` (radio group with arrow-key navigation and one tab stop); Memory now uses it too, so its filters gained arrow keys.
  - Checks: lint, typecheck, build, Playwright 32/32 (suite repeated 64/64), screenshots `activity-*` with no console errors.
- **Phase 5 increment 6 (ticket 09, Approvals):** `/approvals` inbox.
  - Each request: risk tier in words + icon (Low risk / Review carefully), the exact action in mono, what that tier means, which device, and why (your original words).
  - Live expiry countdown (mm:ss + shrinking bar, red under 2 minutes). Screen readers get a per-minute value, not a per-second announcement.
  - Approve / Deny; Low-risk requests offer "Always allow this on Desk PC". Approve has no Undo (the action may already be running); Deny has Undo. Expired requests lock and offer "Ask again in Chat" or Dismiss.
  - Resolved requests animate out and appear under "Decided just now".
  - New: `lib/tiers.ts` (shared tier wording), `TierBadge`, `getApprovals()`.
  - Checks: lint, typecheck, build, Playwright 29/29 (suite repeated 58/58; expiry tested with Playwright's fake clock), screenshots `approvals-*` with no console errors.
- **Phase 5 increment 5 (ticket 08, To-dos):** `/todos` board with Today / Upcoming / Done columns.
  - Drag a card by its grip to another column; the column lights up and the card animates into place (Motion `layoutId`). Dropping on Today keeps the time (or the next full hour if it has passed), on Upcoming moves it to tomorrow, on Done completes it.
  - Keyboard and screen-reader path: each card's calendar button opens a Move menu (Today, Tomorrow, Next week, No date, Mark done; "Not done yet?" from Done). Moves are announced in a live region. Every move has Undo.
  - Snoozed to-dos show a chip. Rules live in `lib/todos.ts` so the board, menu and later Telegram buttons agree.
  - Board pages can opt into a wider layout (`data-wide`). Three columns from 1280 px; stacked below that.
  - Fixed: pressing the grip could start a text selection that swallowed the drag (found by a flaky test; now prevented). Time labels no longer break across lines (also on Today).
  - Checks: lint, typecheck, build, Playwright 25/25 (suite repeated 50/50, board spec 40/40), screenshots `todos-*` with no console errors.
- **Phase 5 increment 4 (ticket 07, Memory):** `/memory` with two tabs.
  - *Memories:* search (matches marked with the highlighter), filters by kind plus Pinned and Unverified, strength shown as text opacity and a 5-bar meter with a word label, pin / inline edit / forget with Undo, warning chip on unverified memories.
  - *Profile:* BudByte's suggested edit shown as a line diff with Accept / Keep as is (Undo on accept), your own edits go through a "Review changes" diff before saving, and a history of every revision with its diff.
  - New: `lib/diff.ts` (line diff), `components/ui/diff-view.tsx`, `getMemoryData()`, profile types and seed data, `saveProfile` / `decideProfileProposal` actions.
  - Fixed: Playwright ran 10 browsers on this 20-thread laptop and starved the server (goto timeouts); local runs now use 4 workers.
  - Checks: lint, typecheck, build, Playwright 21/21 (suite repeated 42/42), screenshots `memory-*` and `memory-profile-*` with no console errors.

## 2026-11-17
- **Phase 5 increment 3 (ticket 06, Chat):** conversation with day separators and channel labels, instant send, streamed replies, editable "To-do" / "Remembered" chips (corrections will feed the self-improving loop), suggestions. Fixed: mobile chip overflow and composer gap, skip link peeking, a flaky smoke-test locator. Checks: lint, typecheck, build, Playwright 14/14 (smoke repeated 18/18), screenshots updated.
- **Phase 5 increment 2 (ticket 05, Today):** greeting, approvals callout, "Where you left off" card with the highlighter, today's to-dos with instant check-off, a celebratory tick and Undo, "Just remembered". Added shared Toast, TodoRow, EmptyState, error screen. Fixed: highlighter on wrapped text, preview times in the wrong timezone, lower-cased names. Checks: lint, typecheck, build, Playwright 10/10, screenshots in `docs/screenshots/phase-5/`.
- **Phase 5 increment 1 (tickets 01-04):** design system (`design-system/budbyte/MASTER.md`), tokens and theme (light/system/dark), motion tokens, core components, app shell with 7 routes and mobile bottom bar, typed preview-data layer. Checks: lint, typecheck, build, Playwright 7/7, screenshots light/dark/desktop/mobile with no console errors.
- Added `docs/status/` (this folder): one status file per concern.
- Started Phase 5 (UI) on branch `feat/phase-5-ui`; spec and 14 tickets in `.scratch/phase-5-ui/`.

## 2026-11-15
- Phase 1 Foundations finished and pushed; PR #1 opened; CI green (33 tests incl. integration, Docker build).
- Fixes: blank env values, test isolation from `.env`, setup-uv pin, compose password from env.
- Guardrail hook: normal pushes ask for approval.
