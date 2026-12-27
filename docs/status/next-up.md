# Next up

In order. Details and steps for unfinished work: [../open-work/README.md](../open-work/README.md).

1. **Finish Phase 4**: record the missing evals (T11), then T12: the owner checklist below, then merge, deploy and retro. PR #21. The rest of [Phase 3 ticket 13](../../.scratch/phase-3-memory/issues/13-review-findings.md) (items 2 to 7) is still open.
2. **Phase 3 follow-ups, parked:** skipped code/security reviews for the ambient recall change, prod smoke test, Phase 3 retro and close. Ticket: [../../.scratch/phase-3-memory/issues/12-ambient-followups.md](../../.scratch/phase-3-memory/issues/12-ambient-followups.md).
3. **Phase 2 leftovers**, any time: optional provider and Langfuse keys (ticket 14, U1-U5); re-check mobile and dark mode.
4. **Phase 5 ticket 14** quality pass (if the owner wants it before Phase 8).
5. **Landing polish**, optional: re-run Lighthouse on the live page, measure on a real phone and a discrete GPU, sharper 3D on phones, the leftovers in [known-issues.md](known-issues.md).

## Owner checklist before the Phase 4 deploy
1. `render login` (the CLI session expired), then check that only `budbyte-api` uses the free hours.
2. Render: confirm `BUDBYTE_CLOUDFLARE_ACCOUNT_ID` and `BUDBYTE_CLOUDFLARE_API_TOKEN` are set.
3. QStash: put both signing keys on Render and create the 10-minute schedule ([../services/upstash.md](../services/upstash.md)). Stop if it asks for a card.
4. Battle test on the **dev** bot (steps in the Verification section of the [spec](../../.scratch/phase-4-commitments/spec.md)). Claude tested with a fake Telegram client only.
5. BotFather `/setcommands` for both bots, with the list in [../services/telegram.md](../services/telegram.md).
6. Approve the merge and the deploy. Migration 0004 runs on production at boot.
7. Decide on PR #11 (UI quality pass): it conflicts, and Phase 4 changed the same screens. Rebase or close.

## Owner pre-merge checklist (Phase 3)
Do these in order. Claude does the rest.
1. Cloudflare: create a free account, copy the Account ID, create a token with **Workers AI Read + Edit**. Setup: [../services/cloudflare.md](../services/cloudflare.md). Put both in `.env` and `.env.prod` (`BUDBYTE_CLOUDFLARE_ACCOUNT_ID`, `BUDBYTE_CLOUDFLARE_API_TOKEN`). Tell Claude if anything asks for a card.
2. Tell Claude to run `just eval-embed` (writes `recall_vectors.jsonl`; check p@5 >= 0.80) and `just eval-record` (new cassettes), then commit the results. Until then the Evals CI job is red.
3. BotFather `/setcommands` for **both** bots (prod and dev) with the list in [../services/telegram.md](../services/telegram.md).
4. ~~GitGuardian: mark incident 43144550 as a false positive~~ Done 2026-12-16.
5. Render: set `BUDBYTE_CLOUDFLARE_ACCOUNT_ID` and `BUDBYTE_CLOUDFLARE_API_TOKEN` **before** the merge, because autodeploy runs migration 0003 on production. Check `BUDBYTE_EMBED_PROVIDER` is `cloudflare`. Steps: [../runbooks/deploy.md](../runbooks/deploy.md).
6. Boot the api locally against the Neon dev branch (print only the host and confirm it is dev), confirm `migrations.done` in the logs and `SELECT extversion FROM pg_extension WHERE extname='vector'` is 0.7 or higher, then run the battle test (spec §6.3).
7. Push, watch CI and CodeRabbit (tick "Trigger review"), then squash-merge.
8. After the deploy: logs show `migrations.done`, `/readyz` ok, RSS well under 512 MB, and a recall smoke test on the prod bot.
