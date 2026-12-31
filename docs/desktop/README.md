# Controlling a PC

How BudByte acts on a Windows PC: who may ask, who decides, and where the code is. Why it is built this way: [ADR 0011](../adr/0011-desktop-protocol.md). What is planned: [spec](../../.scratch/phase-6-desktop/spec.md).

## What it can do (PR A)
| Tier | Actions | Approval |
|---|---|---|
| T0 Automatic | PC status, find a file by name in allowed folders | none, logged |
| T1 Low risk | lock, mute, volume, play / pause / next / previous, open a listed app, folder or site | asked; "Always allow" is offered |
| T2, T3 | everything else | not possible yet; the PC program doesn't know these actions |

## From request to result
1. The owner asks in chat. The `parse_desktop` prompt picks one action from the closed list; code checks it (`graphs/desktop.py`). Forwarded text never starts an action.
2. A row in `desktop_actions` waits as `pending`, for 10 minutes. Telegram shows Approve / Deny; the web shows it under Approvals. Whoever answers first wins, and the other place says "already answered".
3. The server signs an order that is valid for 60 seconds and sends it over the PC's own connection.
4. The PC checks the signature, the time, that the order is new, and its own lists. Then it says "running", acts and reports. Its clock is compared with the server's for every order, so setting it right helps at once.
5. The answer comes from code (`desktop/replies.py`), never from the AI. No "running" within 90 seconds: "your PC didn't answer, so it may not have run". "Running" but no result in 10 minutes: "I don't know if it finished". A result that comes later is sent as a new message. Nothing is repeated.
6. The answer is queued **before** the state is committed. If Redis fails, nothing changed: the PC repeats its result on the next connection, and a deadline is tried again.

## Where the code is
| Part | Where |
|---|---|
| Actions, messages, signing | `packages/protocol` |
| Server: pairing, approvals, connection, deadlines | `services/api/src/budbyte_api/desktop/`, `routes/devices.py` |
| Agent and Telegram | `graphs/desktop*.py`, `telegram/desktop_buttons.py`, `/pair` and `/pc` in `telegram/commands.py` |
| PC program | `services/daemon/src/budbyte_daemon/` |
| Web | `approvals/`, `settings/devices-section.tsx`, `settings/pair-dialog.tsx` |

## The PC program
- **Get it:** CI builds `BudByte-Setup.exe` in the job "Windows program" (artifact `BudByte-Setup`, kept 14 days). It isn't signed, so Windows warns about an unknown publisher.
- **Installs** for the current Windows user in `%LOCALAPPDATA%\Programs\BudByte`, without administrator rights, and starts at sign-in. An update closes the running one first and keeps the settings.
- **Keeps** its lists, its log and its journal in `%LOCALAPPDATA%\BudByte`, and its private key in Windows Credential Manager. The log holds kinds of errors only.
- **Uninstalling** removes all of that. The PC stays listed under Devices as offline until it is removed there.
- **Pairing:** "Get a code" in its window, then `/pair CODE` on Telegram or Settings > Devices, then pick the number the PC shows. One try, 10 minutes.
- **From the project folder:** `uv run budbyte-pc`. `BUDBYTE_SERVER` points it at another api and `BUDBYTE_HOME` at another settings folder. `just pc-build` makes the program without the installer.

## Turning it on or off
- `BUDBYTE_DEVICE_SIGNING_KEY` unset: every PC route answers 503 and the rest of BudByte works. How to make one: [../services/render.md](../services/render.md).
- `BUDBYTE_DESKTOP_ACCESS`: `admin` (default) or `all`. Before `all`, read [../open-work/05-phase-6-desktop.md](../open-work/05-phase-6-desktop.md).

## What goes to an AI provider
Text only: the message, and the names of the PCs and of the listed apps, folders and sites. Results that end up in the chat, such as found file names, are part of later chat turns. Paths, addresses and keys stay on the PC. Images never go to an AI provider; the gateway refuses them.
