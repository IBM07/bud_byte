# Telegram bots

**Status: both bots created; dev token, both webhook secrets, `BUDBYTE_TELEGRAM_BOT_USERNAME=budbyte_dev_bot` and `BUDBYTE_ADMIN_TELEGRAM_ID` (the owner's personal id, not the bot's) are in `.env` (2026-11-28). Prod bot webhook set 2026-11-29** to https://budbyte-api.onrender.com (Render). The dev bot has no webhook.

Telegram is a first-class client: chat, nudges, approvals and remote desktop control all work from the phone.

## What exists
- A prod bot and a dev bot, created with @BotFather. Tokens and the two generated webhook secrets (`BUDBYTE_TELEGRAM_WEBHOOK_SECRET`, `BUDBYTE_TELEGRAM_PATH_SECRET`) are in `.env`.
- Set in `.env` (2026-11-28): `BUDBYTE_TELEGRAM_BOT_USERNAME=budbyte_dev_bot` and `BUDBYTE_ADMIN_TELEGRAM_ID`. `.env.prod` uses `prod_budbyte_bot`; its token is pasted there by the owner.

## To do
1. ~~Set the prod webhook~~ done 2026-11-29 (`uv run --env-file .env.prod budbyte-set-webhook https://budbyte-api.onrender.com`; prod token verified with `getMe` = prod_budbyte_bot). Pong **confirmed 2026-11-29 03:37 IST**: `/start` + 4 messages to @prod_budbyte_bot, 5 `pong 🏓 DB time: …` replies, each within seconds.
   While production is live, don't point the **dev** bot's webhook at a local api (shared Redis; see `upstash.md`).
2. After Vercel: BotFather `/setdomain` with the Vercel domain (Telegram Login widget).

## Commands
| Command | What it does |
|---|---|
| `/start` | Welcome, or confirm a web login |
| `/ping` | Smoke test: replies `pong` with the database time |
| `/where` | "Where was I?" card: title, summary and loose ends of your last conversation |
| `/profile` | Shows your profile and any pending proposal, with Apply and Dismiss buttons |
| `/todos` | Your to-dos: today, overdue, coming up, any time (10 at most), each with a Done button |
| `/nudges` | Tone, quiet hours, check-in, daily limit and time zone, with Pause today / Resume and Tone buttons |
| `/timezone <city>` | Sets your time zone from a city, country or zone name. Without a city it shows the current one |
| `/export` | Sends a zip with everything BudByte keeps about you (5 an hour, shared with the website) |
| `/deleteaccount` | Explains what a delete does. Typing "delete my account" within 5 minutes then erases everything ([ADR 0010](../adr/0010-export-and-account-deletion.md)) |
| `/pair <code>` | Connects the PC that shows this code, after you tap the number it shows. Without a code it explains how. Codes in forwarded messages are refused |
| `/pc` | Each PC (on, offline or paused) with Pause or Resume, and what is always allowed with "Ask every time" |
| `/forget` | Explains how to forget something. The real flow: say "forget my old address"; BudByte shows up to 3 matches as buttons and deletes only what you press |

To-do buttons: under a reply that added a to-do, Undo, +1h, Tonight, Tomorrow morning and No time; under a nudge, Done, Snooze 1h and Tomorrow; under the check-in, Done for each to-do, plus Keep and Drop for a quiet one. A press only ever touches the presser's own to-dos.

PC buttons: under a question about the PC, Approve, Deny and, for low-risk things, "Always allow this". A second press does nothing, and typing "yes" doesn't count. The message is replaced by what happened.

Forget buttons: after a press the reply text stays, a status line is added and only the pressed button is removed. "Keep everything" removes all buttons. Forwarded messages are saved as untrusted memories.

### BotFather `/setcommands` (owner, once per bot)
Run `/setcommands` in @BotFather for **both** the prod bot and the dev bot, and paste:
```
todos - What is on my list
nudges - Reminder settings, pause and tone
timezone - Set my time zone, like: /timezone London
where - Where was I? Recap of my last conversation
profile - Show my profile and proposed changes
pc - My PCs: pause, resume
pair - Connect a PC, like: /pair ABCD-EFGH
forget - Make BudByte forget something
export - Download everything BudByte keeps about me
deleteaccount - Delete my account and all my data
ping - Check the bot is alive
```
(`/start` needs no entry.) How memory works: [../memory/README.md](../memory/README.md). How to-dos and nudges work: [../commitments/README.md](../commitments/README.md).

## Rules
Only the allowlisted Telegram user can control the desktop. Rotate a token with BotFather `/revoke` if it ever leaks.
