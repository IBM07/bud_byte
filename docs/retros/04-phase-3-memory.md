# Retro: Phase 3 (memory)

2026-12-30. Live since 2026-12-16 (PR #19, PR #20); closed two weeks later, together with Phase 4.

| What happened | Why | Fix |
|---|---|---|
| The phase went live without its code review, security review, dev-boot check and battle test, and stayed open for two weeks | Speed was chosen, and nothing forced the skipped steps to come back | Both reviews ran on 2026-12-30 over everything since Phase 3: security found nothing. Skipped steps go in `docs/open-work/` the same day (rule in `CLAUDE.md`) |
| A bug that lost facts was live for 12 days: two facts that differed only in a number were merged | Tests compared texts that were clearly the same or clearly different, never almost the same | Fixed in Phase 4 (`adds_details`), with tests for numbers, dates and names |
| Six smaller memory bugs were found by reading, 11 days after the deploy | Each needed two features at once: pin and correct, long profile and suggestion, edit and waiting suggestion | Fixed in round 3, each with a test that failed first |
| The profile could hold 4000 characters but the buddy read 2000 and the answer had room for even less | The same limit was written down in three places | One constant, `MAX_MARKDOWN` in `memory/config.py` |
| "Forget" deleted the row, but the buddy still knew the fact from the chat | The spec listed where a memory is stored, not everywhere the text can be read from | Fixed in PR #24 (`chat/forget.py`). Specs for deleting must list every place that holds a copy |
| The injection gate stayed red for 11 days, so every deploy had to be started by hand | It was recorded while the main models were at their limit, so the last-resort model answered | Re-recorded with no prompt change. A recording that doesn't finish now keeps the old file and ends with an error |
| Cloudflare hanging made every reply wait 10 s | The timeout was chosen for background work and reused for replies | 3 s for replies, then 30 s without trying; background work keeps 10 s |

Won't fix: the reranker reads only the first 1000 characters (model limit), and `chains.yaml` without a `rerank:` block doesn't load (a broken file should stop the start).
