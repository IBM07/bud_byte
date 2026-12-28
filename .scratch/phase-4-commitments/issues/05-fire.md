Status: done (2026-12-27)
Type: feature
Blocked by: 02, 03
Acceptance: policy, template, fire and button tests; local run

# T5 Send nudges and check-ins, with todo: buttons

Spec: [../spec.md](../spec.md), section T5 and the amendments.

## Comments
- 2026-12-27: the Done, Snooze 1h, Tomorrow, Keep and Drop handlers moved here from T8, so no sent button is ever dead.
- Checked against real Postgres (Neon dev) with fakeredis and a fake Telegram client. That run found upserts on partial indexes failing once Postgres caches the plan (`index_where` must be literal SQL). The same bug was live in Phase 3's profile proposals (`memory/profile.py`); fixed here too.
- Code review fixes: a send that keeps failing is tried again every minute for up to 6 hours; a refused chat (bot blocked) falls back to the web thread; reconcile cannot overwrite a newer time; two tabs saving a zone move dates once; today's to-dos come before old overdue ones; ending a pause early releases what it held; two quick button presses both stay on the message.
- "Quiet for a week" is 6.5 days in code, because check-ins jitter by up to a minute.
