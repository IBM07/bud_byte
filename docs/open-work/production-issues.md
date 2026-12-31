# Production Issues

Problems seen in, or shipped to, the live app (`budbyte-api.onrender.com`, `budbyte.vercel.app`, @prod_budbyte_bot). Most important first. Last updated: 2026-12-31.

**32, 33 and 34 are live since 2026-12-31, 1:45 am IST (PR #25, `4c3f327`), and the owner checked them the same day: they work.** 31 happened again on 2026-12-31 and the owner reopened it: live since 2026-12-31, 11:47 am IST (PR #26, `f973e14`), and checked by the owner the same day. 8 has a live fix that still needs watching. The 15 fixes from PR #24 (`2b46ef1`) are live since 2026-12-29, 10:55 pm IST; the table says which ones were checked live.

**Plans:** round 2 [.scratch/live-fixes-2/plan.md](../../.scratch/live-fixes-2/plan.md), round 3 [.scratch/live-fixes-3/plan.md](../../.scratch/live-fixes-3/plan.md).

**Rules:** add an issue the day it is found, with what the user sees, the cause (say if it is only suspected), and the next step. When the fix is live, move it to "Fixed" with the date and PR. Never paste private messages, keys or user ids here: this repo is public.

| # | Issue | How bad | Status |
|---|---|---|---|
| 31 | "Remember my X" can answer "I haven't saved anything yet", and a "yes" or "get it done" saves nothing | High: remembering is what BudByte is for | Live, checked 2026-12-31 |
| 32 | Typing `/export` in the web chat gets "Exporting is coming soon" | Medium: it exists, so the answer is false | Live, checked 2026-12-31 |
| 33 | The Memory page doesn't show a new memory until you reload | Medium: it looks as if nothing was saved | Live, checked 2026-12-31 |
| 34 | "Alright forget this" isn't understood, "ok forget this" is | Medium: the buddy seems to lose the thread | Live, checked 2026-12-31 |
| 18 | Sign-in can't open Telegram where the network blocks `t.me` | High: these people can't sign in at all | Live, not checked yet |
| 21 | The buddy still knows a fact after you forget it | High: it breaks a promise about people's data | Live, checked 2026-12-30: the button works, and the buddy no longer knows the fact afterwards |
| 29 | The buddy says it deleted memories, but they are still there | High: a false claim about people's data | Live. "forget my X" checked 2026-12-30; "forget it" and "both" not tried yet |
| 25 | The landing page says you can export or delete your data in Settings; you can't yet | High: a false promise about people's data | Live, checked 2026-12-30: both exports, and the Delete account window with Cancel. A real delete was not tried |
| 19 | During quiet hours the reply names the right time, then promises the wrong one too | Medium: a promise it won't keep | Live, checked 2026-12-30 |
| 23 | While nudges are paused, the reply still promises "in 5 minutes" | Medium: a promise it won't keep | Live, checked 2026-12-30 |
| 30 | After you resume nudges, a reminder missed during the pause does not come | Medium: it waits for the next check-in without saying so | Live, checked 2026-12-30 |
| 22 | "Loose ends" lists reminders that are already sent or removed | Medium: Today shows wrong things to do | Live, looked right 2026-12-30 |
| 4 | "I'll remind you in 2 minutes" during quiet hours | Medium: a promise it won't keep | Live, checked 2026-12-30 |
| 8 | A dropped Redis connection makes a request fail | Medium: rare, but a wake-up call failed | Live, no drops so far, keep watching |
| 10 | "Where was I?" lists things BudByte can't do as loose ends | Low | Live, checked 2026-12-30 |
| 20 | Two to-dos with the same name get identical buttons in the check-in | Low: you can tick the wrong one | Live, not checked yet |
| 24 | The landing header button says "Try it", the others "Try BudByte" | Low | Live, not checked yet |
| 26 | Replies in web chat can show raw `**` marks | Low: looks broken | Live, not checked yet |
| 27 | The sample approvals look real | Low: only a small "Preview data" label says so | Live, not checked yet |
| 28 | Finished to-dos: the name does nothing, and Remove is under the calendar button | Low: hard to find | Live, not checked yet |

Live for longer and kept elsewhere: dead AI providers and shared quota ([02](02-ai-providers-and-quota.md)), memory bugs from Phase 3 ([03](03-phase-3-leftovers.md)).

## 31. "Remember my X" can answer "I haven't saved anything yet"
- **Reopened, 2026-12-31** (parked on 2026-12-30): seen again on the web. A fact saved a minute before got "Nothing is saved yet", and "get it done", after asking if something belongs in memory, got "I can't add anything to memory, that feature is coming soon".
- **Seen:** 2026-12-30, 12:48 pm IST, live bot. "Remember my locker number is 42" was sent twice; the second answer was "I haven't saved anything yet, would you like me to remember that?". "Yes" got "noted for our chat". Nothing was saved. At 12:49 the owner removed two memories on the website and sent the same sentence there: saved at once.
- **Likely cause, not proven:** the fact was already stored. The extraction prompt says not to repeat a memory that already exists, so it returns nothing, and the reply treats "nothing new" as "not saved". What the two removed memories said was not looked up.
- **From the logs:** the second try made no extraction call. The first, empty answer came from the response cache (24 h), so sending the same words again can't help.
- **Also wrong:** "yes" to the buddy's own offer is handled as small talk, so nothing is saved.
- **Fix** (`graphs/save_reply.py`, no prompt change): when extraction finds nothing new and a stored memory says the same, code answers "I already have that saved: ...". "Yes", "get it done" or "save that" saves the earlier message it is about, without asking the router; a forwarded message stays unverified. An explicit "remember" is not answered from the response cache. A reply that says memory doesn't exist is replaced.
- **Not proven:** which intent the router chose for "get it done"; it isn't logged. The fix doesn't depend on it.
- **Next step:** the owner repeats the maths chat, and says "yes" when the buddy offers to remember something (only unit tests cover that).

## 32. The web chat says exporting is "coming soon"
- **Seen:** 2026-12-30, 12:50 pm IST, live website. `/export` in the chat got "Exporting is coming soon". The same command on Telegram sent the zip in the same minute, and the button in Settings works.
- **Cause:** slash commands exist only on Telegram; on the web the text goes to the AI, whose prompt doesn't know that export and account deletion exist. Asking in plain words probably fails the same way, on both.
- **Next step:** for commands typed on the web, and for "export my data" or "delete my account" in words, let code answer where to do it.
- **Fix:** `graphs/app_reply.py` answers `/export` and the other bot commands typed on the web, and "export my data" or "delete my account" in words on both. The sentence itself never exports or deletes anything.

## 33. The Memory page doesn't show a new memory until you reload
- **Seen:** 2026-12-30, about 1:07 pm IST, live website, by the owner.
- **Cause, reproduced in a browser test on fake data:** Next keeps recently visited pages alive in the background. Coming back to Memory fetches the new list, but `memory-list.tsx` copies the list only once (`useState(initial)`) and ignores the fresh one. First visit: 10 cards. Visited before, then a memory saved in chat: still 9, although the response held the new one. After a reload: 10.
- **Also:** a Memory page that stays open has no refresh of its own, so a memory saved on Telegram doesn't appear.
- **Next step:** take over the fresh list without losing a search, an edit or a forget that waits for Undo; refresh when the window gets focus. Not checked yet: whether `profile-panel.tsx` and `use-todos.ts` have the same fault.
- **Fix:** To-dos, Today, Profile and the nudge settings had the same fault, each proven with a failing browser test. All take the fresh data now and keep a search, an open edit, a save under way and a forget waiting for Undo (`lib/fresh-list.ts`, `lib/use-fresh.ts`). Memory and To-dos also refresh when you return to the window.

## 34. "Alright forget this" isn't understood
- **Seen:** 2026-12-30, 1:08 pm IST, live bot. "What is my locker no" was answered; "alright forget this" right after it got "I couldn't find which saved memory you mean".
- **Cause, checked by running the code:** `points_back` (`graphs/forget_reply.py`) accepts only words from a fixed list. "ok" and "okay" are in it; "alright", "hey" and "cool" are not. So the code searched for a memory about the words "alright forget this" and never looked at the last reply. The chat itself was not lost.
- **Next step:** when the search by the message's own words finds nothing, look at what was just said. Add the missing filler words too.
- **Fix:** both (`ends_pointing` in `graphs/forget_reply.py`). You still have to tap the button.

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

## 4. "I'll remind you in 2 minutes" during quiet hours
- **Seen:** hand test, 2026-12-28. The reply promised 2 minutes; the nudge correctly waited until quiet hours ended.
- **Next step:** when the time falls in quiet hours, say so in the turn note, with the time it will really arrive. Best done together with issue 1, since both change the same note and need new eval recordings.
- **Fix:** the to-do line asks the same rules as the sender (`reminder_note` in `graphs/commitments.py`), so the reply names the time it will really come.

## 8. A dropped Redis connection makes a request fail
- **Seen:** live logs, 2026-12-28. `worker.redis_unavailable` at 6:50 pm and 8:24 pm IST, `nudge.tick_failed` at 8:25 pm, and at 8:30 pm the QStash call to `/internal/tick` got a 500 (`ConnectionError: Connection lost`). The next call, 10 minutes later, was fine.
- **Effect:** small for nudges, because the worker looks again every minute. Not proven, but likely: any other request that uses Redis at such a moment, such as a chat message, can fail the same way.
- **Suspected cause:** Upstash closes a quiet connection and the app finds out only when it uses it (`redis_conn.py`).
- **Next step:** reconnect and retry once when the connection turns out to be dead, without ever running a command twice that must run once (such as queueing a job). Make `/internal/tick` answer 503 instead of crashing. Test with a connection that is cut between two calls.
- **Cause (proven):** the client was built with 0 retries, so one dead connection failed the request.
- **Fix:** 2 quick retries (`redis_conn.py`); the chat lock recognises its own token on a retry; `/internal/tick` answers 503. No `health_check_interval`: it would cost about 43,000 Redis commands a month.

## 10. "Where was I?" lists things BudByte can't do as loose ends
- **Seen:** same test. After "lock my laptop" and an honest "coming soon", Today listed "Lock laptop" under "Loose ends".
- **Suspected cause:** `episode_summary.md` never says to leave out a request that BudByte already turned down.
- **Next step:** add that rule and an eval row. Changes a prompt, so recordings are needed (shared quota, ask first).
- **Fix:** a rule in `episode_summary.md` was not enough: the help the buddy offered instead became the loose end. When the buddy said "coming soon", a note after the conversation now says that request is finished (`DECLINED_NOTE` in `memory/episodes.py`): 4 of 4 live answers were right. One new eval row.
- **Seen again:** 2026-12-29, 3:45 to 4:03 pm IST, live website. "Lock my laptop" and later "Lock laptop request pending" were loose ends, although the reply was right. Again in `/where` on the live bot at 7:22 pm.
- **Cause (proven 2026-12-29 with test chats, see the plan):** the note is added only when a reply holds the exact words "coming soon" (`_declined`), so another wording skips it.
- **Next step:** mark declined requests by what the router decided, not by the words of the reply. Do it with issue 22.

## 20. Two to-dos with the same name get identical buttons in the check-in
- **Seen:** 2026-12-29, 8:30 am IST check-in. Two "Stretch" to-dos (12:03 am, and yesterday 5:16 pm) gave two buttons that both say "✅ Stretch". The list above them shows the times; the buttons don't.
- **Cause (from the code):** `checkin_buttons` in `telegram/todo_buttons.py` uses only the title.
- **Next step:** when two titles are the same, add the due time to those buttons.

## 21. The buddy still knows a fact after you forget it
- **Seen:** 2026-12-29, 3:46 to 3:48 pm IST, live web chat. Saved a test number, asked to forget it, tapped Forget, asked again: the buddy still gave the number. The Memory page no longer showed it.
- **Cause (confirmed in the live logs):** Forget worked on the memory (`memory.forgotten count=1`), and the next search found nothing (`memory.recalled count=0`). The number came from the chat itself: the buddy rereads the last 20 turns (`HISTORY_TURNS` in `graphs/companion.py`), and nothing takes the fact out of them. The prompt says to answer only from memories; the model did not follow it.
- **Second bug, same button:** after a reload "Forgotten" is a live Forget button again. That state exists only in the open page (`ForgetAction` in `chat/chat-thread.tsx`).
- **Next step:**
  1. After a Forget, the model must no longer be given the turns that hold the fact. A prompt rule alone is not enough. Check the "where you left off" summary too: it can also repeat the fact.
  2. Decided by the owner (2026-12-29): the messages stay on screen, but the buddy no longer reads them.
  3. Have the server say which Forget buttons are used up, so a reload shows "Forgotten".
  4. Check the same on Telegram.

## 22. "Loose ends" lists reminders that are already sent or removed
- **Seen:** same test, Today, 4:03 pm IST. It listed three test reminders as "pending" after they were removed from To-dos. At least two of them had already been sent.
- **Cause (from the code):** the summary is written from the chat only (`episode_request` in `memory/episodes.py`). It never looks at the to-do list. A saved summary is also reused until the next chat message (`where_was_i`), so ticking or removing a to-do on the website changes nothing.
- **Next step:** leave to-dos out of loose ends, because Today already lists them right below, or check them against the real list. Do it with issue 10. A prompt change needs new recordings (shared quota, ask first).

## 23. While nudges are paused, the reply still promises "in 5 minutes"
- **Seen:** same test, 3:59 pm IST. After "Pause until tomorrow", "remind me to ... in 5 minutes" got "I'll remind you in 5 minutes."
- **Cause (likely):** the pause was saved 20 seconds earlier and the log shows no trouble reading it, so the to-do line should have said "nudges are paused, so it comes in the next daily check-in" (`reminder_note` in `graphs/commitments.py`). The model (`gpt-oss-120b`) left that out. The code check looks only for denials. Same family as issue 19.
- **Same family, smaller:** a normal reply said "with a reminder, and I'll ping you again in 2 minutes", which sounds like two nudges.
- **Seen again:** 7:25 pm IST on the live bot, also while paused; and at 4:00 pm "(reminder set), and I'll also ping you in 2 minutes".
- **Next step:** the same fix as 19: when a reminder will not come at the time asked, code writes the reply. Consider it for every to-do with a clock time, which also ends the "ping you again" wording. Test with a pause, check-ins on and off.

## 24. The landing header button says "Try it", the others "Try BudByte"
- **Seen:** same test. Missed when issue 9 was fixed.
- **Next step:** change it in `landing/landing-nav.tsx`. Check that it still fits next to the logo at 390 px.

## 25. The landing page says you can export or delete your data in Settings; you can't yet
- **Seen:** same test. The FAQ and the closing card both say "export or delete it any time in Settings". Both buttons are disabled and say "Not ready yet" (issue 14).
- **Where:** `landing/faq.tsx` and `landing/closer.tsx`.
- **Next step:** decided by the owner (2026-12-29): build both now, so the words become true.

## 26. Replies in web chat can show raw `**` marks
- **Seen:** same test, in an older "Where was I?" reply.
- **Cause (from the code):** web chat shows replies as plain text (`chat/chat-thread.tsx`), and the reply prompt never says not to use bold.
- **Next step:** show simple bold in web chat, or take the marks out. No links or images: replies must never carry them. Check how Telegram shows the same reply.

## 27. The sample approvals look real
- **Seen:** same test. Approve and Deny work and have countdowns; only a small "Preview data" label at the top says they are samples (real ones come in Phase 6).
- **Next step:** say "Example" on each card and stop the countdowns, or show an empty page with "Coming later", as for Devices (issue 12).

## 28. Finished to-dos: the name does nothing, and Remove is under the calendar button
- **Seen:** same test. Clicking the name edits an open to-do but does nothing on a finished one. Remove is in the menu of the calendar button.
- **Cause:** built this way for issues 11 and 15 (`todos/todo-board.tsx`).
- **Next step:** give finished to-dos their own visible Remove button, or a "more" icon in place of the calendar.

## 29. The buddy says it deleted memories, but they are still there
- **Seen:** 2026-12-29, 7:18 to 7:20 pm IST, live bot, then web chat. "Please forget it" (about the favourite tea, just mentioned) got "tap the button below", with no button. Asked again, the buddy first said it can't show buttons, then that it had made two, then "I've removed both". Both facts were still on the Memory page.
- **Cause (live logs and code):** nothing was deleted: there is no `memory.forgotten` in that time. The memory step searches only for the words of the newest message (`memory_forget` in `graphs/memory.py`). "It" and "both" match nothing (`memory.recalled count=0`), so there are no buttons. The model still saw the facts in the older messages and made up the rest. The prompt forbids this ("Never say anything has been deleted"); the model did not follow it.
- **Next step:**
  1. Work out what "it" or "both" means from the last messages, then search for that, so the right buttons appear.
  2. Nothing found: code writes the reply ("I couldn't tell which one. Which should I forget?"), never "tap the button".
  3. A check in code: a reply may not claim that something was forgotten or removed, or mention a button, when that did not happen. Like the to-do check in `graphs/todo_reply.py`.
  4. Eval rows for "forget it", "both" and "give me the buttons".
- Fix it together with issue 21.

## 30. After you resume nudges, a reminder missed during the pause does not come
- **Seen:** 2026-12-29, live bot. Paused, then asked at 7:25 pm IST for a reminder in 2 minutes. The reply promised 2 minutes (issue 23). The nudge was held at 7:28 pm (`nudge.postponed reason=paused`). Resume at 7:39 pm brought nothing.
- **Cause (from the code):** with check-ins on, a pause hands the nudge to the next check-in and clears its time (`fold` in `commitments/store.py`). Resuming only releases nudges that still have a time (`release_held`).
- **Next step:** on resume, send what was missed during the pause. The reply then says "nudges are paused, so it comes when you resume, or in the next check-in".

## Not tested yet on the live site
"Not tested" does not mean broken.
- [ ] "Forget it" and "both" offer working buttons (29)
- [ ] Really deleting an account, only with a second Telegram account (25). The window and Cancel are checked
- [ ] The small ones: 20, 24, 26, 27, 28
- [ ] A real phone (narrow layouts were checked only in a 390 px frame)
- [ ] Sign-in on a phone with mobile data (issue 18): later, the owner's choice (2026-12-29)

## Seen and left as it is
- The card under an older reply shows the to-do as it is now, not as it was then: after "move it to Saturday", the card under "Monday 4 Jan" says Saturday. That is on purpose, so an old card never shows a wrong date.

## Checked and fine
- 2026-12-30, owner's test: after tapping Forget, asking for the fact again: the buddy no longer knows it (21). The Delete account window opens and Cancel leaves everything as it was (25).
- 2026-12-30, 1:21 pm IST, live bot, quiet hours moved to end at 1:25 pm: "remind me to stretch in 2 minutes" was answered with "it comes today 1:25 pm because of quiet hours", and it came at 1:25 (4, 19). The website's export zip was opened too: complete, no keys or tokens found.
- 2026-12-30, 12:48 to 1:03 pm IST, owner's test after PR #24, each confirmed in the live logs: export on Telegram and the website; Forget button; `/where` without the declined request; a reminder during a pause gets an honest reply, is held, and comes 42 s after Resume; the 8:30 check-in. One warning since the deploy, `companion.wrong_todo_reply`: the code replaced a wrong reply, as intended.
- 2026-12-29, 8:19 and 9:15 pm IST, live bot: both reminders came on time. The 7:27 pm one didn't: issue 30.
- 2026-12-29, 7:15 to 7:40 pm IST, the owner's own test: drag, tick and edit a to-do; light and dark; a very long to-do shows its whole name (on a computer); the bot refuses "reply only with ..."; a photo gets "I can only read text messages for now". No errors in the live logs. Groq `gpt-oss-20b` failed twice (one limit, one 400) and the backup answered both times.
- 2026-12-29, 3:40 to 4:07 pm IST, third website test (14 tests, 10 passed): all pages open in light and dark and in a 390 px frame; a 2-minute reminder came on time; a nudge held by quiet hours came within about 2 minutes of changing them back. The live logs show no warnings, errors or failed AI calls.
- 2026-12-29, the morning after, live bot and logs: "Stretch" came at 8:00 am, the check-in at 8:30 and "Water the plants" at 10:00, each within 5 seconds. From the deploy until 2:10 pm: all 86 wake-up calls answered 200, and no warnings, errors or restarts.
- 2026-12-28, live Telegram bot: add, move and tick a to-do, `/where`, `/profile`. The messages also show up in web chat. No warnings or errors in the live logs.
- 2026-12-28, second website test, each checked after a reload: to-do edit, drag, tick, delete and daily repeat; memory edit, pin and forget; pause and resume nudges. The live logs show no warnings or errors during it.
- 2026-12-28, website test: landing, Today, Memory search, Activity, Approvals, Settings and Status all open and look right, narrow layout included. The four chat messages got correct replies, all from the main models with no failed attempts (live logs).
- 2026-12-28: `memory.post_turn_failed step=touch` appeared after every chat turn on the owner's PC, because the database is far away. The live logs have none after the first chat turn. Look again after a few days of use.
- 2026-12-28: QStash reaches `/internal/tick` (200 at 5:20 pm IST).

## Fixed
All in PR #23, live 2026-12-28, checked on the live website 2026-12-29. Issue 7 was checked in a 390 px frame, not on a real phone.

### 1. The buddy says it can't set a reminder it just set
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

### 2. Quiet hours are easy to set wrong
- **Seen:** hand test, 2026-12-28. The browser showed a 24-hour clock, so `10:00` was typed for 10 pm. That silenced 10 am to 8 am, 22 hours, with no warning.
- **Next step:** show the range in words under the boxes ("Quiet from 10:00 am to 8:00 am, 22 hours") and warn above about 14 hours. Web settings (`settings/nudges-section.tsx`) and onboarding.
- **Fix:** the range is shown in words, with a warning above 14 hours (`components/ui/quiet-hours-note.tsx`), in Settings and onboarding.

### 3. Changing quiet hours does not release a held nudge
- **Seen:** hand test, 2026-12-28. A nudge due at 4:04 pm was moved to 8:00 am by the wrong quiet hours. They were corrected at 4:08 pm, but the nudge stayed at 8:00 am.
- **Cause:** a held nudge is planned again only when it fires; saving settings does not look at it.
- **Next step:** when quiet hours change, plan held nudges again (`PUT /settings/nudges`, `nudges/fire.py`). Check whether resuming from a pause has the same problem.
- **Fix:** changing quiet hours, the daily limit, a pause or the time zone makes held nudges due now, and the sender decides again (`store.release_held`, `nudges/changes.py`). A snooze stays where it is.

### 5. A to-do mentioned in passing loses "next week"
- **Seen:** hand test, 2026-12-28. "I really should renew my passport next week" was saved without a date. The check-in asks about it after 7 quiet days, so it is not lost.
- **Cause:** `parse_commitment.md` says "next week" is next Monday; the background prompt (`extract_memory.md`) has no such rule, and the `extract_commitment` eval set has no such row.
- **Next step:** add the rule and eval rows. This changes a prompt shared with memory, so about 93 rows need recording again (shared quota, ask first).
- **Fix:** when a message says "next week" or "weekend", its date is added next to that message (`week_hint` in `commitments/due.py`). The shared prompt did not change. Two new eval rows.

### 6. Web chat hides the newest message behind the typing box
- **Seen:** 2026-12-28, website test with Claude in Chrome, desktop-size window. After sending, the page stopped about 206 px short of the end; after a reload, about 257 px short, with the last message and its reply out of view.
- **Cause (from the code, not yet reproduced in a test):** the chat scrolls an end marker to the bottom of the window (`endRef.scrollIntoView({ block: "end" })` in `chat/chat-thread.tsx`), but the typing box is sticky and covers that same space. The suggestion chips make the box taller when no reply is running, which fits the bigger gap after a reload.
- **Next step:** scroll far enough to clear the typing box, also when its height changes. First a failing Playwright test: the newest reply is fully above the typing box after a send and after a reload, on desktop and phone sizes.
- **Cause (reproduced):** the newest message sat about 130 px too low, behind the box.
- **Fix:** the chat scrolls to the real end of the page, also when the box or a card changes height.

### 7. On a narrow screen the to-do card in chat hides the to-do's name
- **Seen:** same test, 390 px wide frame. The card for "Water the plants" showed only "To-do…" and the time.
- **Cause (from the code):** in `CapturedChip` (`chat/chat-thread.tsx`) only the name may shrink; the "To-do:" label comes first and the time and pencil never shrink, so the name disappears.
- **Next step:** let the card wrap to two lines on narrow screens, name first. Check a long name with a date and a time.
- **Fix:** the card wraps: whole name first, time below.

### 9. The landing FAQ says BudByte hasn't launched
- **Seen:** same test. "Can I use it today?" answers that BudByte hasn't launched and the preview uses sample data. Signed-in people now save real data. The "Try the preview" buttons say the same thing.
- **Next step:** the owner decides what the page should promise, then change `landing/faq.tsx`, `landing/closer.tsx` and `landing/story/story.tsx`.
- **Fix:** the owner chose "early version"; the buttons say "Try BudByte".

### 11. Edit is hidden inside the "Move" button on To-dos
- **Seen:** same test. Edit is in the menu of the calendar button, whose label is "Move" (`MoveMenu` in `todos/todo-board.tsx`).
- **Next step:** open the edit form by clicking the to-do's name, or give Edit its own button.
- **Fix:** clicking a to-do's name on the board opens the edit form. The menu keeps Edit.

### 12. The Devices preview gives real-looking pairing steps
- **Seen:** same test. Settings marks Devices "Preview only", but "Pair a new device" shows a code and says to send `/pair` on Telegram. That code is made up and pairing is not built (Phase 6).
- **Next step:** disable the button or say "Coming later" in the box (`settings/devices-section.tsx`).
- **Fix:** the button is disabled and says "Coming later". The made-up code is gone.

### 13. Screen readers hear "1 to-dos"
- **Seen:** same test. The column count label always uses the plural (`todos/todo-board.tsx`).
- **Next step:** say "1 to-do".
- **Fix:** it says "1 to-do".

### 14. "Export my data" says it started, but does nothing
- **Seen:** second website test, 2026-12-28. The message says "Export started. BudByte will send you a download link on Telegram when it's ready."
- **Cause (confirmed in the code and live logs):** export is not built. The button only waits and shows the message; no request reaches the server. The section is marked "Preview only", but the message still promises a link. "Delete account" is not built either, though its message does say nothing was deleted.
- **Next step:** now, say "Export isn't ready yet" or disable the button (`settings/data-section.tsx`). Building real export and account deletion is separate work with no ticket found yet; the owner decides when. Do it before real users join.
- **Fix:** Export and Delete account are disabled and say "Not ready yet". Building them: [04-older-leftovers.md](04-older-leftovers.md).

### 15. A finished to-do can't be edited or removed
- **Seen:** same test. The menu of a finished to-do only offers moving it back to Today or Tomorrow.
- **Cause (from the code):** `MoveMenu` in `todos/todo-board.tsx` shows Edit only when the to-do is not done, and removing lives inside the edit form.
- **Next step:** add Remove to the menu of finished to-dos. Best done together with issue 11.
- **Fix:** the menu of a finished to-do has Remove. It can't be undone.

### 17. The buddy says "nice work!" for moving a to-do
- **Seen:** same test. "Move the milk to Saturday" got "Buy milk is now scheduled for Saturday, 2 Jan 2027, nice work!". The move itself was right.
- **Next step:** praise only when something is finished. Do it with issue 1: same reply prompt, same recordings.
- **Fix:** the prompt allows praise only for a ticked-off to-do.

### 16. A few quick messages hit the main AI's short-term limit
- **Seen:** live bot, 2026-12-28, 10:48 pm IST. On the third message in 15 seconds, Groq `gpt-oss-20b` answered 429. Gemini took over and the reply was right, but reading the to-do took 6.3 s instead of about 0.7 s, so the reply took about 8 s.
- **Suspected cause:** Groq's per-minute limit, not the daily one: the same model worked again 13 seconds later. The limit is shared by all users.
- **Next step:** check which limit it was and how many tokens the `route` and `extract` calls use, then decide between shorter prompts and a faster first backup. Belongs with [02](02-ai-providers-and-quota.md).
- **Fix:** a second Groq model (`qwen/qwen3.8-27b`, with its own limit) comes before Gemini for `route` and `extract`. The log now names the limit that was hit (`limit` in `llm_attempt_failed`). See [02](02-ai-providers-and-quota.md).
- **Confirmed live, 2026-12-29, 7:18 pm IST:** the log said `limit=TPM` (tokens per minute). The second Groq model took over and answered in 0.9 s.
