# Phase 6: control your PC from Telegram (spec)

Approved by the owner 2026-12-31.

## Context
BudByte remembers and nudges, but it can't act on the PC yet. The router already recognises `desktop_action`, and the reply is "coming later". The Approvals and Devices screens exist with no server behind them. Goal: with only a phone, you can use your Windows PC through Telegram, approve anything risky, and see a log of what happened.

**Decided by the owner (2026-12-31)**
- Remote control comes first. The full app window and "Where was I?" from PC activity are later steps.
- Actions: get a file, see the screen, record the screen, lock / sleep / mute / pause media, open things, run a test through Claude in Chrome, start a Google Meet.
- Browser jobs: one approval per job, and only on sites listed beforehand.
- The PC program is a Python tray program.

**Not in this phase:** Tauri window, PC activity in "Where was I?", nudges that offer to do the chore, typing or clicking for you outside browser jobs, deleting, shutting down, free-form commands, auto-update, repeating "every 20 minutes" reminders.

**It would be a failure if** something risky ran without your OK, BudByte said it did something it didn't, or a trick message made the PC act.

## Approaches
| Option | Trade-off |
|---|---|
| **Python tray program (picked)** | Shares code and tests with the server, and the later app can wrap it. Plain settings window, bigger download, possible false antivirus warnings |
| Tauri window + Python helper | Best looking, but two programs to package and update |
| Rust only | Smallest, but a new language and no shared code |

## What you would see
```
You:      send me the invoice pdf from downloads
BudByte:  Send this file from Desk PC to this chat?
          invoice-march.pdf · Downloads · 1.2 MB
          Review carefully · expires in 10 min
          [Approve] [Deny]
You:      (Approve)
BudByte:  Sent ✅  + the file
```

## Design

### Actions (a fixed list; the AI only picks one and fills in details)
| Level | Actions | Approval |
|---|---|---|
| T0 Automatic | PC status; find a file by name in allowed folders | None, logged |
| T1 Low risk | Lock, mute / volume, play / pause, open a listed app, folder or site | Ask; "Always allow" is offered |
| T2 Review carefully | Send a file, screenshot, screen recording, sleep, browser job, Google Meet | Ask every time |
| T3 Blocked | Delete, pay, send to anyone else, shut down, type, run commands | Refused |

- Files, screenshots and recordings go **only to your own Telegram chat**, also when you ask on the web. The server passes them on and doesn't keep them. This changes the T3 wording in `apps/web/src/lib/tiers.ts` from "sending" to "sending to other people".
- Recording: 10, 30, 60 or 120 seconds, no sound, under 50 MB. Photos over 10 MB go as a document.
- A forwarded message can never start an action (reuse the `trust` value in `graphs/supervisor.py`).

### Connection and pairing
- The PC opens one WebSocket to the api (`/device/ws`), pings every 30 s and reconnects with growing pauses. Nothing is opened on the router.
- **Pairing:** the tray shows a short code and a number. Send `/pair CODE` on Telegram, or type the code in Settings > Devices, then pick the matching number. Reuse the pattern in `auth/codes.py`: hashed, single use, 10 minutes, one try.
- The PC makes its own Ed25519 key, kept in Windows Credential Manager, and proves it with a challenge on each connect. The server signs every order with a new key, `BUDBYTE_DEVICE_SIGNING_KEY`. Each order has a device id, expiry and one-time id.
- Feature access: `BUDBYTE_DESKTOP_ACCESS=admin` by default (only your Telegram account), `all` later for the beta. Each PC obeys only its paired owner.

### Approvals and truth
- One table holds each request from asked to finished: `pending → approved → sent → running → done / failed / unknown`, or `denied / expired / cancelled`. Changing state is one conditional update, so two taps can't run it twice.
- The approval covers the exact action. For a file that means path, size and changed-time, and the PC checks them again before sending.
- If the PC is offline, BudByte says so and doesn't ask for approval. An approved order is valid for 60 seconds.
- If the connection drops midway, the PC reports from its own journal on reconnect. Otherwise the answer is "I don't know if it finished". Nothing is ever repeated automatically.
- All these replies are written by code, not the AI (rule from retro 05).

### Safety on the PC (still holds if the server is hacked)
- Allowed folders, apps and sites are changed **only on the PC**, and all start empty. The settings window suggests Downloads.
- Real paths are resolved first, so shortcuts and links can't lead outside. Secret-looking files (`.env`, keys, browser profiles) are refused.
- Tray notice for every action, a different icon while capturing, and Pause in the tray, on Telegram (`/pc`) and on the web.
- Limits per user: 60 actions an hour, 500 MB a day. File names, prompts and contents are never logged by the server; Activity keeps a short summary.

### Browser jobs (only if the test in step 0 passes)
- **Changed 2026-12-31 (owner), after the first test:** jobs run in a **separate BudByte browser profile**, not the everyday browser. Its traffic goes through a small filter in the PC program that only lets listed sites through. The user installs the Claude extension there once and signs in only to what jobs need. A rule inside Claude Code alone let a link click leave the list ([ticket 00](issues/00-spikes.md)). Still to test in PR C: the signed-in profile, locked screen, Stop, screenshots, Meet.
- The job must not load the user's claude.ai connectors (`--strict-mcp-config`, `ENABLE_CLAUDEAI_MCP_SERVERS=false`).
- The PC starts the installed Claude Code with `--chrome` in an empty folder, with only the browser tools, the listed sites, a time limit and a turn limit. The prompt goes in through standard input, never the command line.
- The approval shows your exact words, the sites and the time limit. Progress, screenshots and the result come to Telegram, with a **Stop** button.
- Google Meet is a ready-made browser job that creates a meeting and sends you the link. Sharing the screen in Meet is **not promised**: Chrome's own share window may be out of the extension's reach.
- Needs your paid Claude plan. It's an optional extra, off by default.

### Limits to accept
- The PC must be on, awake and online. An optional "keep awake while plugged in" switch helps, off by default.
- Screenshots and recordings need an **unlocked** screen, so after "lock my PC" they stop working until someone unlocks it.
- Windows will probably warn about an unknown publisher, because a certificate costs money.

## How it fits the code
| Part | Where |
|---|---|
| Shared messages and action list | new `packages/protocol` (`budbyte_protocol`, pydantic), used by both sides |
| PC program | new `services/daemon` (`budbyte_daemon`): connection, policy, actions, journal, tray, settings window |
| Server logic | new `budbyte_api/desktop/`: store, pairing, signing, policy, hub, replies |
| Routes | new `routes/devices.py` (WebSocket, pairing, list / pause / remove, approvals, file upload) |
| Database | `migrations/versions/0005_desktop.py`: `devices`, `desktop_actions`, `desktop_grants`; optional `tier` on `activity`. Only adds things, so the old version still runs |
| Agent | new `graphs/desktop.py` node beside `graphs/commitments.py`, with a `parse_desktop` prompt and chain; remove `desktop_action` from `NOT_YET_BUILT` in `graphs/companion.py` |
| Telegram | `/pc`, `/pair` and `pc:` buttons in `telegram/commands.py`; photo, video and streamed upload in `telegram/client.py` |
| Export and delete | new tables in `account/export.py`; deleting an account also disconnects its PCs |
| Web | real data in `lib/data/index.ts` and `actions.ts` for Approvals and Devices, using `useFresh`; remove `seed.ts`. Deny becomes final, so its Undo goes |

- **Worker to PC:** Postgres is the truth. A Redis publish wakes the process holding the connection, which also survives the overlap of two servers during a deploy.
- **Free limits:** heartbeats never touch Postgres. "Online" is a Redis key refreshed every 5 minutes, about 9k commands a month per PC.
- **Build setup:** the Docker image and `.dockerignore` must include `packages/protocol`; ruff now skips all of `packages`, so narrow that to `packages/api-client`; Windows-only packages get a `win32` marker so Linux CI still installs.

## Build order
Each step has its own tickets and tests, written first. Three PRs, each usable alone. I stop and report after each PR.

**0. Prove the risky parts (throwaway code, no PR)**
1. `claude -p --chrome` runs with nobody at the keyboard: also with the screen locked, stoppable, with screenshots coming back. **A listed-sites limit must really block an unlisted site.** If it can't, browser jobs stop here and I come back to you.
2. A packed Python tray program starts, connects and isn't blocked by Windows on your PC. Compare recording libraries for size and speed.
3. Creating a Meet returns a link.

**PR A. Connect and approve**
1. Spec, tickets, ADR 0011 (desktop protocol and trust), GLOSSARY terms (Device, Desktop action, Approval, Grant).
2. `packages/protocol`, signing, expiry and replay tests.
3. Migration 0005, store, state changes, export and delete.
4. Pairing and WebSocket hub.
5. PC program: tray, settings window, pairing, policy, journal; T0 and T1 actions.
6. Agent node, Telegram buttons and commands, code-written replies.
7. Web Approvals and Devices, `just gen`, browser tests, screenshots in both themes at phone and desktop size.
8. Installer and a Windows CI job.

**PR B. Files and screen:** send a file, screenshot, recording, sleep, daily limits.

**PR C. Browser jobs (only if step 0 passed):** job runner, progress and Stop, listed sites, Google Meet, router examples.

**Close:** docs, `docs/open-work/`, `CLAUDE.md`, memory, retro.

## Checks
- **Every PR:** `just check`, CI green (integration tests run there), `/code-review` and `/security-review`, plus `matt-code-review` against the spec.
- **Safety tests:** changed, expired, replayed or wrong-PC orders are refused; double tap runs once; another user's button does nothing; a link out of an allowed folder is refused; a swapped file is refused; forwarded text starts nothing; a dropped connection never repeats an action.
- **Agent eval:** new `desktop` golden set (right action and details, unclear requests ask back, trick messages do nothing). `route` and `injection` must not get worse.
- **By hand before each merge:** a full day-in-the-life list on the dev bot, dev database and the real PC, with you on your phone (lesson from retro 05: 34 live issues).
- **After deploy:** `/readyz`, logs, pair, lock, one file, Redis and bandwidth use after a day. Rolling back the app needs no database change.

## I will ask you before
- Running step 0 in your Chrome (it uses your Claude plan).
- Installing packages: `pystray`, `pillow`, `keyring`, `mss`, a recording library, `pywin32`, `pycaw`, PyInstaller, and Inno Setup.
- Recording evals, because they use the live app's free AI quota. I'll give the exact number first.
- Every merge and deploy, and publishing the installer on GitHub.

**You will need to:** add `BUDBYTE_DEVICE_SIGNING_KEY` on Render before PR A is merged, pair your PC, and set the allowed folders, apps and sites.

## My calls (tell me if any is wrong)
- Lock and mute can be set to "Always allow", so locking from outside is instant.
- Finding a file shows its name without asking, but only inside allowed folders.
- The first release is for your account only.
- No sound in recordings, two minutes at most.
- The branch starts from `origin/main` and carries the local docs commit `bf14ca8`. The untracked PDF stays out of git.
