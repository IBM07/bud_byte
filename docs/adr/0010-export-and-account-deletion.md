# 10. Export and account deletion

Date: 2026-12-29 · Status: accepted (owner decision 2026-12-29). Builds on [ADR 0001](0001-hosting-and-runtime-topology.md).

## Context
- The landing page promises that users can export or delete their data in Settings. Until now neither existed.
- User data lives in three places: Postgres tables, the chat thread (LangGraph checkpoints, no link to the user row), and Redis.
- Nobody but the solo developer can repair a half-finished delete.

## Decision
**Delete at once and for good.** No waiting period and no "deleted" flag: keeping data for 30 days after "delete" would surprise people, and needs a cleanup job.

- Both clients need the typed phrase "delete my account". The web dialog offers the export first and starts on Cancel. Telegram asks after `/deleteaccount`, waits 5 minutes, and ignores forwarded messages.
- Under the user's turn lock, in this order:
  1. the chat thread;
  2. the user row; every table with user data is deleted with it (`ON DELETE CASCADE`), plus sign-in links by email address;
  3. a marker in Redis (`account:deleted:<user id>`, 7 days), then every Redis key that carries one of the user's ids.
- If a step fails before the user row is gone, the account still exists and asking again finishes the job. Redis leftovers expire within two days.
- The marker stops waiting jobs and turns, so they can't write a chat thread for a user who no longer exists.
- **Export** is one zip, built in memory, never stored: a text to read and JSON files. At most 5 an hour, shared by both clients.
- Left out of the export: AI keys (only that one is saved), session tokens, hashes and embeddings.
- `tests/test_account.py` fails when a new table is missing from the export or doesn't go away with its user.

## What a delete can't reach
The screen says this: messages in the user's own Telegram, what was already sent to AI providers, and database backups until they expire. Langfuse would belong here too, but has no keys in production; **add it to both texts if that changes.**

## Consequences
- A mistaken delete can't be undone.
- Writing to the bot after a delete starts a new, empty account.
- `scan` over all Redis keys on each delete. Fine while there are few users; an index per user would replace it.
