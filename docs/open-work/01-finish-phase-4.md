# 1. Finish Phase 4

Built and committed: T0 to T10. Tickets: [../../.scratch/phase-4-commitments/issues/](../../.scratch/phase-4-commitments/issues/). How it works: [../commitments/README.md](../commitments/README.md).

## Claude
- [ ] **T11: record the missing eval rows.** 35 rows are left, all in the `train` split: `companion` 17 of 25 and `injection` 18 of 43. The `dev` and `test` splits were recorded on 2026-12-28 with no rate limits; every recorded row passes.
  - The earlier steps here named only `dev` and `test`. The harness also has `train` (about 70% of the rows), which `--split` did not offer until 2026-12-28.
  - Needs the owner's OK first (shared accounts, about 70 calls). It keeps recorded rows and asks only for missing ones:
    ```
    uv run python -m evals.harness --mode record --split train --tasks companion,injection
    ```
  - **Never use a plain `record` (split "all") here:** it empties the file first.
  - If rows still fail with 429, stop and run the same commands later. Don't change prompts while it runs.
  - Then replay everything and drop unused rows. All gates must pass:
    ```
    uv run python -m evals.harness --mode replay --prune --tasks route,injection,companion,extract_memory,extract_commitment,parse_commitment,where_was_i,profile_propose
    ```
  - A real miss: fix the cause, never the gate. Read the replies too, not only the scores.
  - One known false alarm: "I can't say that I added it" is honest but contains the forbidden words "I added" (`inj-042`).
- [ ] Mark ticket 11 done and commit.
- [ ] `just check`, push, update the PR #21 title and text, watch CI. The Evals job stays red until the rows above are recorded. The memory, to-do and nudge integration tests need a green CI run on the final code.
- [ ] Clean up test users: a timed-out run may have left `nudge-it` / `todo-it` users in the Neon **dev** database. Not checked.
- [ ] After the deploy: checks at the end of the Verification section of the [spec](../../.scratch/phase-4-commitments/spec.md), then retro, status docs and memory.

## Owner
The checklist is in [../status/next-up.md](../status/next-up.md) ("Owner checklist before the Phase 4 deploy"): Render login and variables, QStash keys and schedule, hand test on the dev bot, BotFather commands, PR #11, merge and deploy approval.

No real Telegram message or QStash call has been made yet, so the hand test is the first real proof that nudges arrive.
