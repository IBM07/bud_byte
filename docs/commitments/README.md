# To-dos and nudges (Phase 4)

Source of truth for how BudByte picks up what you said you'd do, and reminds you. Code: `services/api/src/budbyte_api/commitments/` and `nudges/`. Terms (Commitment, Nudge, Check-in, Quiet hours, Repeat): [../../GLOSSARY.md](../../GLOSSARY.md). Why this scheduler: [ADR 0009](../adr/0009-nudge-scheduler.md). Tickets: `.scratch/phase-4-commitments/`.

## Data (migration `0004_commitments`)
- **commitments**: title, optional context, `due_at` with `due_kind` (`none`, `date`, `datetime`), status (`open`, `snoozed`, `done`), repeat rule, the user's own words (`quote`), the message it came from, and `next_nudge_at`. The same title and due time can exist only once among to-dos that aren't done. A date-only to-do is stored as midnight in the user's zone.
- **nudge_settings**: tone, channel (`telegram` or `web`), quiet hours, most nudges per day, check-in on/off and time, `paused_until`.
- **activity**: what was sent, and what came of it.
- `users.timezone_confirmed`: false until the web app or `/timezone` has told us the zone.

Every query filters on the user.

## Getting a to-do out of a message
| Path | When | What happens |
|---|---|---|
| Asked for ("remind me to…", "move the Sam call to Friday", "done with rent") | The router says `commitment` | `graphs/commitments.py` makes the changes before the reply. The reply may only confirm the lines that node wrote. Those lines go in an `<app_note>` right before the user's words (`turn_note` in `graphs/companion.py`): in the long system prompt, models skipped them and denied changes that had been made |
| In passing ("I'll call Sam tomorrow") | Any other message | The background memory job finds it in the same model call as the memories (`commitments/capture.py`). The Telegram reply gets a 📌 line and Undo; the web chip shows up on the next refresh |

- **Dates:** the model only reports the words' day, clock or offset. `commitments/due.py` works out the moment, in the user's zone.
- **Both in one message:** "I'm allergic to nuts, remind me to tell the chef" also goes through memory extraction, for memories only.
- **Trust:** forwarded text never creates or changes a to-do.
- **The reply tells the truth:** each line says when the reminder will really come, using the same rules as the sender (`reminder_note` in `graphs/commitments.py`). If every change worked, the reply is held until complete, and one that denies the change is replaced by a fixed confirmation (`graphs/todo_reply.py`). Logs: `companion.wrong_todo_reply`, `companion.todo_confirmed_by_code`. The evals judge the model without this check.
- **Held reminders are confirmed by code:** when quiet hours or a pause will hold the reminder, no model writes the reply (`held_reply` in `graphs/todo_reply.py`). When it comes on time, a reply that promises a second reminder is replaced.
- **"Next week"** in a message mentioned in passing: `week_hint` puts the date beside the message, because the shared memory prompt has no such rule.
- **Failure:** the buddy says it couldn't do it, and the background job doesn't add the to-do afterwards. Up to 10 changes per message; it says what it left out.
- **"Tomorrow"** counts from when the message was sent, even when the job runs after midnight.
- **History:** the chat history looks to-dos up by message each time, so a chip shows the to-do as it is now and disappears once it is done or removed.

## Repeats
Daily, weekdays, weekly (chosen days) or monthly. Finishing one creates the next in the same transaction and skips missed days; undoing that removes the next one if it wasn't touched. A month without that day uses its last day. A repeat gains or loses its time of day together with its to-do.

## Sending
1. After each commit, `next_nudge_at` goes into a Redis sorted set.
2. A ticker in the worker looks at the set every 60 s and queues what is due. It rebuilds the set from Postgres at start and once a day. In production, QStash calls `POST /internal/tick` every 10 minutes, which also keeps Render awake ([../services/upstash.md](../services/upstash.md)).
3. `nudges/fire.py` checks that the to-do still wants this nudge, then `nudges/policy.py` decides, in this order:

| Situation | Check-in on | Check-in off |
|---|---|---|
| Paused | Goes into the check-in | Waits for the end of the pause |
| More than 2 hours late | Goes into the check-in | Sent if nothing below applies |
| Quiet hours | Waits until they end | Same |
| Daily limit reached | Goes into the check-in | Waits for the next day |
| Otherwise | Sent | Sent |

- **Settings changed:** new quiet hours, daily limit, pause or time zone make every held nudge due now, and the table above decides again (`store.release_held`). A snooze is not a held nudge and stays put.
- **Resuming early** also sends the timed reminders that fell due during the pause and were left for the check-in (`release_held(missed_since=...)`). The daily limit and quiet hours still count.
- **Turning the check-in off** decides again about the reminders of the last two days that were left for it, because it will not come.
- One nudge per due time, no repeat pings. A date-only to-do comes up only in the check-in.
- The check-in lists up to 5 to-dos: today's first, then overdue ones. It is skipped when there is nothing to say.
- A failed send is tried again every minute for up to 6 hours. If Telegram refuses the chat, the nudge goes to the web chat instead.
- Web nudges are messages in Chat. There is no push.
- Templates, not a model, write nudges (`nudges/templates.py`), so they cost no credits.

## Clients
- **Telegram:** `/todos`, `/nudges`, `/timezone <city>` and buttons on nudges and replies. Commands: [../services/telegram.md](../services/telegram.md).
- **API:** `GET/POST /commitments`, `PATCH/DELETE /commitments/{id}`, `GET /activity`, `GET/PUT /settings/nudges`. 60 to-do writes a minute per user. `PATCH` returns `following` when finishing a repeat made the next one.
- **Web:** To-dos board, Today, Activity, Settings > Nudges, onboarding step 3 and chat chips. Rules shared by the screens live in `apps/web/src/lib/todos.ts`; times are always in the account's zone (`lib/zoned.ts`), not the browser's.

## Evals
`parse_commitment` (accuracy) covers direct requests and `extract_commitment` (F1) covers promises in passing. Rows for to-dos also sit in `route`, `companion` and `injection`. Gates: `evals/gates.yaml`.

## Limits we accept
- Setting the time zone keeps date-only to-dos on their date, but a to-do with a time keeps that moment ("in 20 minutes" must not move). `/timezone` says so.
- "Put it back" after removing a to-do restores everything except the words it was picked up from.
- The passive path can miss a promise or pick up something that wasn't one: that is what Undo is for.
- A chat chip can't edit a repeat; the To-dos page can.
- The web lists the newest finished to-dos only, and says so when there are more.
- Logs carry counts and ids, never titles or message text.
