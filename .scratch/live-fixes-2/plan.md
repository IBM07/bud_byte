# Plan: fix all open live issues, and build data export and account deletion

**Status: step 4 tested with real AI questions (2026-12-29, results below). Nothing is implemented yet: the owner turns on plan mode first.** Written 2026-12-29.

Issue details and evidence: [production-issues.md](../../docs/open-work/production-issues.md) (4, 10, 18 to 30).

## Owner decisions
- After Forget, the old messages stay on screen, but the buddy can't read them any more.
- Build the real export and delete buttons now, not only the words.
- Phone sign-in on mobile data is tested later.
- One plan, one PR. No fixing before approval.

## Rules for this work
- Branch `fix/live-issues-2`, started from `docs/telegram-sign-in-blocked` so its PR carries the issue list. One commit per step, failing test first.
- No database migration and no new services or costs.
- The router and main reply prompts do not change, so few AI recordings are needed. Eval gates are never loosened.
- Delete is only ever tested on test data and a throwaway account, never on the owner's.

## Step 1. Forget really forgets (21, 29)
1. **The buddy stops reading old messages.** On Forget, the chat thread stores "read nothing before this moment". One shared filter applies it everywhere old turns go to an AI: router, to-do reader, reply, summary. Works the same for the chat button, the Memory page and Telegram.
   - Trade-off: the buddy also loses the rest of the recent conversation. Picking out only the messages with the fact would be guesswork and could leave it behind. Memories, to-dos and profile are not affected.
2. **Summaries.** The current "Where you left off" text, and the one from when the fact was saved, are cleared. Clear the current one's cache too, so it is rewritten without the old messages.
3. **"It" and "both".** If the message itself finds no memory, look with the last few messages. If the previous reply offered Forget buttons, offer those again.
4. **Code writes the forget reply**, not the AI: "Tap the one to forget" with real buttons, or "I couldn't tell which one. What should I forget?"
5. **No false claims.** For a few turns after a forget request, a reply that says something was deleted, or that mentions a button, is replaced by the reply from point 4.
6. **After a reload** a used button shows "Forgotten": the chat history says which memories are gone.
7. If the profile still holds the words of the forgotten fact, say so and link to the profile. It is the user's own text, so it is not edited silently.

Files: `graphs/{state,supervisor,companion,commitments,memory}.py`, new `graphs/forget_reply.py`, `memory/{service,episodes}.py`, `routes/{memory,chat}.py`, `telegram/memory_buttons.py`, `chat/chat-thread.tsx`.

## Step 2. Honest reminder replies (4, 19, 23)
- Held back by quiet hours or a pause: code writes the reply, with the time it will really come. The AI's words are not used.
- Reminder comes as asked: the AI still writes it, but a second promise ("I'll also ping you") is replaced by the code reply.
- Tests: "in 2 minutes" during quiet hours, during a pause with check-ins on and off, and the three real replies from the live test.

Files: `graphs/{todo_reply,commitments,companion}.py`.

## Step 3. Resume brings back missed reminders (30)
- On resume, a reminder that fell due during the pause and was never sent goes out within about a minute. The daily maximum still counts. Ones from before the pause stay with the check-in.
- The reply during a pause says: "it comes when you resume, or in the next check-in".

Files: `commitments/store.py`, `nudges/changes.py`, `graphs/commitments.py`.

## Step 4. "Where was I?" (10, 22)
- A request the buddy turned down is marked when it happens, and that exchange is left out of what the summary AI reads. No more searching for the words "coming soon", except for old messages.
- To-dos are never loose ends, because Today lists them. The summary AI is told which ones exist, and code removes any that still slip in.
- Raise the answer limit from 600 to 1500 tokens. The main model thinks before it answers and ran out.
- `episode_summary.md` stays as it is: the note about to-dos was enough.

**Tested 2026-12-29, 26 questions, no limit hit.** Made-up chats modelled on the live one; script: `wwi_experiment.py.txt`.

| Version | Runs | Wrong loose ends |
|---|---|---|
| Today's code | 11 | 3, all about the laptop, once word for word as live ("Lock laptop request pending") |
| New (declined exchange left out, to-dos listed in a note) | 15 | 0 |

- Issue 10, cause proven: the note is skipped when the reply doesn't hold the words "coming soon".
- Error 400, cause proven: on 7 of the 20 questions with the 600 limit, Groq `gpt-oss-20b` returned nothing. Three of those chats, asked again with 1500, all worked and used 591 to 1,035 tokens. The backup had answered and hid it.
- Issue 22 (finished reminders) did not show up with today's code in these chats, so the fix is not proven by them. The code filter covers it and needs its own unit test.
- "Forget the locker number" appeared as a loose end in 3 of the new runs. Step 1 hides those messages once the user taps Forget.

Files: `memory/episodes.py`, `graphs/{state,companion}.py`, `graphs/prompts/episode_summary.md`, `evals/sets/where_was_i.jsonl`.

## Step 5. Sign-in where `t.me` is blocked (18)
- Links use `https://telegram.me/...`: `routes/auth.py`, `onboarding.tsx`. `rememberBot` understands both addresses.
- The "Tap this number" screen also gets "Open the Telegram app" (`tg://resolve?...`), which needs no web page.

## Step 6. Export my data (new, 14 and 25)
- `GET /me/export` returns a zip at once: one readable file, plus JSON for memories, to-dos, chat, profile, summaries, activity and settings. Nothing is stored on the server.
- Left out: AI keys, session tokens, internal hashes, other people's data.
- Signed-in user only, a few times per hour. The button downloads the file and shows an error if it fails.
- Telegram: `/export` sends the same file to the user's private chat.

Files: new `account/export.py`, `routes/account.py`, `telegram/{client,commands}.py`, `settings/data-section.tsx`.

## Step 7. Delete account (new, 14 and 25)
- Settings: a warning box that offers export first, Cancel focused, and typing "delete my account" (decision of 2026-11-18). Telegram: `/deleteaccount`, then the same phrase within 5 minutes.
- Erased: the chat thread, then the user and everything linked to them (memories, to-dos, profile, summaries, activity, settings, AI keys, usage, all sessions), then their Redis keys and planned nudges. It can be run again if it stops halfway.
- Jobs already waiting for a deleted user do nothing. The browser is signed out.
- A test walks through every table, so a table added later can't be forgotten.
- The screen says plainly what we can't erase: messages already sent to free AI providers, short-lived database backups, and the messages in the user's own Telegram app. Writing to the bot again starts a new, empty account.
- Check whether production sends traces to Langfuse. If so, cover those too.

Files: new `account/delete.py`, `routes/account.py`, `worker.py`, `redis_keys.py`, `settings/data-section.tsx`.

With steps 6 and 7 live, the landing page's "export or delete it any time in Settings" is true, so 25 needs no new words. **Never merge one without the other.**

## Step 8. Small website and bot fixes
| Issue | Change |
|---|---|
| 20 | Same-named to-dos in the check-in get their time on the button |
| 24 | The header button says "Try BudByte" (check 390 px) |
| 26 | `**` marks are taken out on the server and from old replies on screen |
| 27 | Approvals shows "Coming later" instead of sample requests, until Phase 6. The screen's code stays |
| 28 | Finished to-dos get their own Remove button |

## Step 9. Check, review, ship
1. **AI questions: 26 of the approved 35 are used.** The new limit changes every "Where was I?" request, so all 21 rows plus about 6 new ones are recorded again. **Ask the owner for up to 40 more.** On a 429: stop and report.
2. `just gen`, `just check`, browser tests, screenshots (desktop and 390 px, light and dark).
3. `/code-review` and `/security-review`, with extra care for steps 6 and 7.
4. Update the docs: `docs/memory/`, `docs/commitments/`, `docs/auth/`, an ADR for account deletion, open work, status.
5. Push, draft PR, CI. **Then stop and ask before merging or going live.**

## After it is live
- The owner repeats: forget "it", a reminder in a pause then Resume, `/where`, export.
- Delete is tried with a second Telegram account.
- The owner adds `/export` and `/deleteaccount` to the bot's command list in BotFather.
- Later: phone sign-in on mobile data.
- If something breaks: roll back to `cf86b60`. There is no migration to undo.
