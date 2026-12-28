# Production Issues

Problems seen in, or shipped to, the live app (`budbyte-api.onrender.com`, `budbyte.vercel.app`, @prod_budbyte_bot). Most important first. Last updated: 2026-12-28, the day Phase 4 went live.

**Rules:** add an issue the day it is found, with what the user sees, the cause (say if it is only suspected), and the next step. When the fix is live, move it to "Fixed" with the date and PR. Never paste private messages, keys or user ids here: this repo is public.

| # | Issue | How bad | Status |
|---|---|---|---|
| 1 | The buddy says it can't set a reminder it just set | High: people stop trusting it | Open, fix proposed |
| 2 | Quiet hours are easy to set wrong | Medium: nearly all nudges held, with no hint | Open |
| 3 | Changing quiet hours does not release a held nudge | Medium: a nudge comes hours late | Open |
| 4 | "I'll remind you in 2 minutes" during quiet hours | Medium: a promise it won't keep | Open |
| 5 | A to-do mentioned in passing loses "next week" | Low: saved without a date | Open |

Live for longer and kept elsewhere: dead AI providers and shared quota ([02](02-ai-providers-and-quota.md)), memory bugs from Phase 3 ([03](03-phase-3-leftovers.md)).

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

## 2. Quiet hours are easy to set wrong
- **Seen:** hand test, 2026-12-28. The browser showed a 24-hour clock, so `10:00` was typed for 10 pm. That silenced 10 am to 8 am, 22 hours, with no warning.
- **Next step:** show the range in words under the boxes ("Quiet from 10:00 am to 8:00 am, 22 hours") and warn above about 14 hours. Web settings (`settings/nudges-section.tsx`) and onboarding.

## 3. Changing quiet hours does not release a held nudge
- **Seen:** hand test, 2026-12-28. A nudge due at 4:04 pm was moved to 8:00 am by the wrong quiet hours. They were corrected at 4:08 pm, but the nudge stayed at 8:00 am.
- **Cause:** a held nudge is planned again only when it fires; saving settings does not look at it.
- **Next step:** when quiet hours change, plan held nudges again (`PUT /settings/nudges`, `nudges/fire.py`). Check whether resuming from a pause has the same problem.

## 4. "I'll remind you in 2 minutes" during quiet hours
- **Seen:** hand test, 2026-12-28. The reply promised 2 minutes; the nudge correctly waited until quiet hours ended.
- **Next step:** when the time falls in quiet hours, say so in the turn note, with the time it will really arrive. Best done together with issue 1, since both change the same note and need new eval recordings.

## 5. A to-do mentioned in passing loses "next week"
- **Seen:** hand test, 2026-12-28. "I really should renew my passport next week" was saved without a date. The check-in asks about it after 7 quiet days, so it is not lost.
- **Cause:** `parse_commitment.md` says "next week" is next Monday; the background prompt (`extract_memory.md`) has no such rule, and the `extract_commitment` eval set has no such row.
- **Next step:** add the rule and eval rows. This changes a prompt shared with memory, so about 93 rows need recording again (shared quota, ask first).

## Checked and fine
- 2026-12-28: `memory.post_turn_failed step=touch` appeared after every chat turn on the owner's PC, because the database is far away. The live logs have none after the first chat turn. Look again after a few days of use.
- 2026-12-28: QStash reaches `/internal/tick` (200 at 5:20 pm IST).

## Fixed
Nothing yet.
