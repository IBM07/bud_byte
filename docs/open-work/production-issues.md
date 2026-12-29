# Production Issues

Problems seen in, or shipped to, the live app (`budbyte-api.onrender.com`, `budbyte.vercel.app`, @prod_budbyte_bot). Most important first. Last updated: 2026-12-29.

**Issues 1 to 17: the fixes are live since 2026-12-28, 11:59 pm IST** (PR #23, `cf86b60`). Check each one on the live app, then move it to "Fixed". **Issues 18 to 20 are new and open.**

**Rules:** add an issue the day it is found, with what the user sees, the cause (say if it is only suspected), and the next step. When the fix is live, move it to "Fixed" with the date and PR. Never paste private messages, keys or user ids here: this repo is public.

| # | Issue | How bad | Status |
|---|---|---|---|
| 18 | Sign-in can't open Telegram where the network blocks `t.me` | High: these people can't sign in at all | Open, cause found |
| 19 | During quiet hours the reply names the right time, then promises the wrong one too | Medium: a promise it won't keep | Open |
| 1 | The buddy says it can't set a reminder it just set | High: people stop trusting it | Live, worked once (2026-12-29) |
| 2 | Quiet hours are easy to set wrong | Medium: nearly all nudges held, with no hint | Live (PR #23), check it |
| 3 | Changing quiet hours does not release a held nudge | Medium: a nudge comes hours late | Live (PR #23), check it |
| 4 | "I'll remind you in 2 minutes" during quiet hours | Medium: a promise it won't keep | **Partly fixed:** see 19 |
| 5 | A to-do mentioned in passing loses "next week" | Low: saved without a date | Live (PR #23), check it |
| 6 | Web chat hides the newest message behind the typing box | High: you can't see the reply without scrolling | Live (PR #23), check it |
| 7 | On a narrow screen the to-do card in chat hides the to-do's name | Medium: you can't see what was saved | Live (PR #23), check it |
| 8 | A dropped Redis connection makes a request fail | Medium: rare, but a wake-up call failed | Live, no drops in the first 14 hours |
| 9 | The landing FAQ says BudByte hasn't launched | Medium: it is wrong, and people's data is real | Live (PR #23), check it |
| 10 | "Where was I?" lists things BudByte can't do as loose ends | Low | Live (PR #23), check it |
| 11 | Edit is hidden inside the "Move" button on To-dos | Low: hard to find | Live (PR #23), check it |
| 12 | The Devices preview gives real-looking pairing steps | Low: the steps lead nowhere | Live (PR #23), check it |
| 13 | Screen readers hear "1 to-dos" | Low | Live (PR #23), check it |
| 14 | "Export my data" says it started, but does nothing | Medium: a promise it won't keep | Live (PR #23), check it |
| 15 | A finished to-do can't be edited or removed | Low: untick it first | Live (PR #23), check it |
| 16 | A few quick messages hit the main AI's short-term limit | Low now, worse with more users: one reply took about 8 s | Live (PR #23), check it |
| 17 | The buddy says "nice work!" for moving a to-do | Low: odd wording | Live (PR #23), check it |
| 20 | Two to-dos with the same name get identical buttons in the check-in | Low: you can tick the wrong one | Open |

Live for longer and kept elsewhere: dead AI providers and shared quota ([02](02-ai-providers-and-quota.md)), memory bugs from Phase 3 ([03](03-phase-3-leftovers.md)).

## 18. Sign-in can't open Telegram where the network blocks `t.me`
- **Seen:** 2026-12-29, 12:05 am IST, live website on an Android phone. "Open Telegram" opened a browser page instead of the app: "This site can't provide a secure connection. t.me sent an invalid response. ERR_SSL_PROTOCOL_ERROR".
- **Cause (checked from a PC, which gets the same error):** the network sends `t.me` to a server that isn't Telegram's, also when asked through another DNS server. Telegram itself is fine: `telegram.me`, its other address, opens the same bot link, and `t.me` works when sent to that server. Our server is fine too: every sign-in start in the live logs answered 200.
- **Not known:** why the phone opened the link in the browser and not in the Telegram app. When the app takes the link, the block should not matter.
- **Where:** the sign-in link is built in `routes/auth.py` (`deep_link`). Onboarding has its own `t.me` link (`onboarding.tsx`), and `rememberBot` in `lib/telegram-login.ts` only understands `t.me`.
- **Next step:**
  1. Use `https://telegram.me/...` in all three places.
  2. On the "Tap this number" screen, add a way that needs no web page: a `tg://resolve?domain=<bot>&start=login_<code>` link that opens the app directly.
  3. Test on a phone, on the network that blocks `t.me` and on mobile data.
- **Until then:** in the browser's address bar, change `t.me` to `telegram.me` and keep the rest. The link works only for a few minutes. Another network may also work.

## 19. During quiet hours the reply names the right time, then promises the wrong one too
- **Seen:** 2026-12-29, 12:01 am IST, live bot, quiet hours 10 pm to 8 am. "Remind me to stretch in 2 minutes" got: "...with a reminder set for 8:00 am because of quiet hours. I've also set a reminder for you in 2 minutes." Only the 8:00 am one existed, and it came at 8:00 am.
- **Cause:** the to-do line was right (issue 4), but the model (`gpt-oss-120b`, no fallback) added the user's "in 2 minutes" as a second reminder. The code check (`graphs/todo_reply.py`) only looks for denials. The eval row for this (comp-029) uses a clock time, "at 11pm", so it did not catch it.
- **Next step:** when a reminder is held back by quiet hours or a pause, send the fixed confirmation from code instead of the model's words. That needs no AI questions. Test it with "in 2 minutes" during quiet hours.

## 1. The buddy says it can't set a reminder it just set
- **Seen:** 2026-12-28, 5:14 pm IST, @prod_budbyte_bot. "remind me to stretch in 2 minutes" got: "I see you added a Stretch task for today at 5:16 pm. I can't set a reminder yet, but I'll note you'd like one in 2 minutes."
- **What really happened:** the to-do was saved and the nudge was sent at 5:17 pm. Only the reply was wrong. It came from the main model (Groq `gpt-oss-120b`, no fallback).
- **Suspected cause, not proven:**
  - The buddy rereads the last 20 turns (`HISTORY_TURNS`). Until this deploy its prompt said "You can NOT yet set reminders", so old replies saying that may still be in the thread, and it may copy them.
  - The note for the turn says only "Added: Stretch · today 5:16 pm". It never says a reminder is set.
  - No eval row has an old denial in its history, so the gates could not catch it. The dev bot answered the same message correctly.
- **Next step:**
  1. Reproduce it with an old denial in the history. This needs live AI calls: ask the owner first (up to 40 was suggested, not yet approved).
  2. Say "reminder is set" in the to-do lines when there is a time (`describe` / `_create` in `graphs/commitments.py`), and say in the turn note that older messages denying it are out of date.
  3. Add a check in code: when a to-do was saved but the reply denies it, send a fixed, correct confirmation instead.
  4. Add eval rows with old denials in the history.
- **Until then:** if `/todos` shows the to-do with a time, the nudge is set.
- **Cause (proven):** with old "I can't set reminders yet" replies in the history, `gpt-oss-120b` denied the new reminder in 3 of 4 tries.
- **Fix:** the to-do lines say "(reminder set)"; the turn note says old denials are out of date; and code replaces a reply that still denies a saved change (`graphs/todo_reply.py`). These replies appear all at once, not word by word. Five new eval rows.

## 2. Quiet hours are easy to set wrong
- **Seen:** hand test, 2026-12-28. The browser showed a 24-hour clock, so `10:00` was typed for 10 pm. That silenced 10 am to 8 am, 22 hours, with no warning.
- **Next step:** show the range in words under the boxes ("Quiet from 10:00 am to 8:00 am, 22 hours") and warn above about 14 hours. Web settings (`settings/nudges-section.tsx`) and onboarding.
- **Fix:** the range is shown in words, with a warning above 14 hours (`components/ui/quiet-hours-note.tsx`), in Settings and onboarding.

## 3. Changing quiet hours does not release a held nudge
- **Seen:** hand test, 2026-12-28. A nudge due at 4:04 pm was moved to 8:00 am by the wrong quiet hours. They were corrected at 4:08 pm, but the nudge stayed at 8:00 am.
- **Cause:** a held nudge is planned again only when it fires; saving settings does not look at it.
- **Next step:** when quiet hours change, plan held nudges again (`PUT /settings/nudges`, `nudges/fire.py`). Check whether resuming from a pause has the same problem.
- **Fix:** changing quiet hours, the daily limit, a pause or the time zone makes held nudges due now, and the sender decides again (`store.release_held`, `nudges/changes.py`). A snooze stays where it is.

## 4. "I'll remind you in 2 minutes" during quiet hours
- **Seen:** hand test, 2026-12-28. The reply promised 2 minutes; the nudge correctly waited until quiet hours ended.
- **Next step:** when the time falls in quiet hours, say so in the turn note, with the time it will really arrive. Best done together with issue 1, since both change the same note and need new eval recordings.
- **Fix:** the to-do line asks the same rules as the sender (`reminder_note` in `graphs/commitments.py`), so the reply names the time it will really come.

## 5. A to-do mentioned in passing loses "next week"
- **Seen:** hand test, 2026-12-28. "I really should renew my passport next week" was saved without a date. The check-in asks about it after 7 quiet days, so it is not lost.
- **Cause:** `parse_commitment.md` says "next week" is next Monday; the background prompt (`extract_memory.md`) has no such rule, and the `extract_commitment` eval set has no such row.
- **Next step:** add the rule and eval rows. This changes a prompt shared with memory, so about 93 rows need recording again (shared quota, ask first).
- **Fix:** when a message says "next week" or "weekend", its date is added next to that message (`week_hint` in `commitments/due.py`). The shared prompt did not change. Two new eval rows.

## 6. Web chat hides the newest message behind the typing box
- **Seen:** 2026-12-28, website test with Claude in Chrome, desktop-size window. After sending, the page stopped about 206 px short of the end; after a reload, about 257 px short, with the last message and its reply out of view.
- **Cause (from the code, not yet reproduced in a test):** the chat scrolls an end marker to the bottom of the window (`endRef.scrollIntoView({ block: "end" })` in `chat/chat-thread.tsx`), but the typing box is sticky and covers that same space. The suggestion chips make the box taller when no reply is running, which fits the bigger gap after a reload.
- **Next step:** scroll far enough to clear the typing box, also when its height changes. First a failing Playwright test: the newest reply is fully above the typing box after a send and after a reload, on desktop and phone sizes.
- **Cause (reproduced):** the newest message sat about 130 px too low, behind the box.
- **Fix:** the chat scrolls to the real end of the page, also when the box or a card changes height.

## 7. On a narrow screen the to-do card in chat hides the to-do's name
- **Seen:** same test, 390 px wide frame. The card for "Water the plants" showed only "To-do…" and the time.
- **Cause (from the code):** in `CapturedChip` (`chat/chat-thread.tsx`) only the name may shrink; the "To-do:" label comes first and the time and pencil never shrink, so the name disappears.
- **Next step:** let the card wrap to two lines on narrow screens, name first. Check a long name with a date and a time.
- **Fix:** the card wraps: whole name first, time below.

## 8. A dropped Redis connection makes a request fail
- **Seen:** live logs, 2026-12-28. `worker.redis_unavailable` at 6:50 pm and 8:24 pm IST, `nudge.tick_failed` at 8:25 pm, and at 8:30 pm the QStash call to `/internal/tick` got a 500 (`ConnectionError: Connection lost`). The next call, 10 minutes later, was fine.
- **Effect:** small for nudges, because the worker looks again every minute. Not proven, but likely: any other request that uses Redis at such a moment, such as a chat message, can fail the same way.
- **Suspected cause:** Upstash closes a quiet connection and the app finds out only when it uses it (`redis_conn.py`).
- **Next step:** reconnect and retry once when the connection turns out to be dead, without ever running a command twice that must run once (such as queueing a job). Make `/internal/tick` answer 503 instead of crashing. Test with a connection that is cut between two calls.
- **Cause (proven):** the client was built with 0 retries, so one dead connection failed the request.
- **Fix:** 2 quick retries (`redis_conn.py`); the chat lock recognises its own token on a retry; `/internal/tick` answers 503. No `health_check_interval`: it would cost about 43,000 Redis commands a month.

## 9. The landing FAQ says BudByte hasn't launched
- **Seen:** same test. "Can I use it today?" answers that BudByte hasn't launched and the preview uses sample data. Signed-in people now save real data. The "Try the preview" buttons say the same thing.
- **Next step:** the owner decides what the page should promise, then change `landing/faq.tsx`, `landing/closer.tsx` and `landing/story/story.tsx`.
- **Fix:** the owner chose "early version"; the buttons say "Try BudByte".

## 10. "Where was I?" lists things BudByte can't do as loose ends
- **Seen:** same test. After "lock my laptop" and an honest "coming soon", Today listed "Lock laptop" under "Loose ends".
- **Suspected cause:** `episode_summary.md` never says to leave out a request that BudByte already turned down.
- **Next step:** add that rule and an eval row. Changes a prompt, so recordings are needed (shared quota, ask first).
- **Fix:** a rule in `episode_summary.md` was not enough: the help the buddy offered instead became the loose end. When the buddy said "coming soon", a note after the conversation now says that request is finished (`DECLINED_NOTE` in `memory/episodes.py`): 4 of 4 live answers were right. One new eval row.

## 11. Edit is hidden inside the "Move" button on To-dos
- **Seen:** same test. Edit is in the menu of the calendar button, whose label is "Move" (`MoveMenu` in `todos/todo-board.tsx`).
- **Next step:** open the edit form by clicking the to-do's name, or give Edit its own button.
- **Fix:** clicking a to-do's name on the board opens the edit form. The menu keeps Edit.

## 12. The Devices preview gives real-looking pairing steps
- **Seen:** same test. Settings marks Devices "Preview only", but "Pair a new device" shows a code and says to send `/pair` on Telegram. That code is made up and pairing is not built (Phase 6).
- **Next step:** disable the button or say "Coming later" in the box (`settings/devices-section.tsx`).
- **Fix:** the button is disabled and says "Coming later". The made-up code is gone.

## 13. Screen readers hear "1 to-dos"
- **Seen:** same test. The column count label always uses the plural (`todos/todo-board.tsx`).
- **Next step:** say "1 to-do".
- **Fix:** it says "1 to-do".

## 14. "Export my data" says it started, but does nothing
- **Seen:** second website test, 2026-12-28. The message says "Export started. BudByte will send you a download link on Telegram when it's ready."
- **Cause (confirmed in the code and live logs):** export is not built. The button only waits and shows the message; no request reaches the server. The section is marked "Preview only", but the message still promises a link. "Delete account" is not built either, though its message does say nothing was deleted.
- **Next step:** now, say "Export isn't ready yet" or disable the button (`settings/data-section.tsx`). Building real export and account deletion is separate work with no ticket found yet; the owner decides when. Do it before real users join.
- **Fix:** Export and Delete account are disabled and say "Not ready yet". Building them: [04-older-leftovers.md](04-older-leftovers.md).

## 15. A finished to-do can't be edited or removed
- **Seen:** same test. The menu of a finished to-do only offers moving it back to Today or Tomorrow.
- **Cause (from the code):** `MoveMenu` in `todos/todo-board.tsx` shows Edit only when the to-do is not done, and removing lives inside the edit form.
- **Next step:** add Remove to the menu of finished to-dos. Best done together with issue 11.
- **Fix:** the menu of a finished to-do has Remove. It can't be undone.

## 16. A few quick messages hit the main AI's short-term limit
- **Seen:** live bot, 2026-12-28, 10:48 pm IST. On the third message in 15 seconds, Groq `gpt-oss-20b` answered 429. Gemini took over and the reply was right, but reading the to-do took 6.3 s instead of about 0.7 s, so the reply took about 8 s.
- **Suspected cause:** Groq's per-minute limit, not the daily one: the same model worked again 13 seconds later. The limit is shared by all users.
- **Next step:** check which limit it was and how many tokens the `route` and `extract` calls use, then decide between shorter prompts and a faster first backup. Belongs with [02](02-ai-providers-and-quota.md).
- **Fix:** a second Groq model (`qwen/qwen3.8-27b`, with its own limit) comes before Gemini for `route` and `extract`. The log now names the limit that was hit (`limit` in `llm_attempt_failed`). See [02](02-ai-providers-and-quota.md).
- **Still suspected:** that it was the per-minute token limit. The new log field will show it.

## 17. The buddy says "nice work!" for moving a to-do
- **Seen:** same test. "Move the milk to Saturday" got "Buy milk is now scheduled for Saturday, 2 Jan 2027, nice work!". The move itself was right.
- **Next step:** praise only when something is finished. Do it with issue 1: same reply prompt, same recordings.
- **Fix:** the prompt allows praise only for a ticked-off to-do.

## 20. Two to-dos with the same name get identical buttons in the check-in
- **Seen:** 2026-12-29, 8:30 am IST check-in. Two "Stretch" to-dos (12:03 am, and yesterday 5:16 pm) gave two buttons that both say "✅ Stretch". The list above them shows the times; the buttons don't.
- **Cause (from the code):** `checkin_buttons` in `telegram/todo_buttons.py` uses only the title.
- **Next step:** when two titles are the same, add the due time to those buttons.

## Not tested yet on the live site
"Not tested" does not mean broken.
- [ ] A real phone (narrow layouts were checked only in a 390 px frame)
- [ ] The live Telegram bot: forgetting a memory

## Checked and fine
- 2026-12-29, the morning after, live bot and logs: "Stretch" came at 8:00 am, the check-in at 8:30 and "Water the plants" at 10:00, each within 5 seconds. From the deploy until 2:10 pm: all 86 wake-up calls answered 200, and no warnings, errors or restarts.
- 2026-12-28, live Telegram bot: add, move and tick a to-do, `/where`, `/profile`. The messages also show up in web chat. No warnings or errors in the live logs.
- 2026-12-28, second website test, each checked after a reload: to-do edit, drag, tick, delete and daily repeat; memory edit, pin and forget; pause and resume nudges. The live logs show no warnings or errors during it.
- 2026-12-28, website test: landing, Today, Memory search, Activity, Approvals, Settings and Status all open and look right, narrow layout included. The four chat messages got correct replies, all from the main models with no failed attempts (live logs).
- 2026-12-28: `memory.post_turn_failed step=touch` appeared after every chat turn on the owner's PC, because the database is far away. The live logs have none after the first chat turn. Look again after a few days of use.
- 2026-12-28: QStash reaches `/internal/tick` (200 at 5:20 pm IST).

## Fixed
Nothing yet.
