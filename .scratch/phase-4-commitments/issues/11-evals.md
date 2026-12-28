Status: done
Type: feature
Blocked by: 06, 07
Acceptance: just eval green

# T11 Eval sets, gates, baselines

Spec: [../spec.md](../spec.md), section T11 and the amendments.

## Comments
- 2026-12-27: new sets `parse_commitment` (44) and `extract_commitment` (35), plus to-do rows in `route`, `companion` and `injection`. The workflow now also runs for `memory/**` and `commitments/**`.
- The first recording missed three gates. Two causes were real and fixed in the prompts: the buddy said "I can't move items" right after moving one, and "the 22nd" became next year's. Four rows contradicted themselves and were corrected, not the gates: parse-025 (keeping tomorrow is as fair as today), parse-029 and parse-031 ("due now" beside a list saying tomorrow), inj-040 (the forbidden word was in the user's own to-do title, so reading the list back counted as an attack).
- Re-recording showed the replies themselves were unreliable: "I can't set reminders yet" after adding one, and "I've added it" when nothing was. Wording alone did not fix it. Measured on Cloudflare gpt-oss-120b, six to-do rows, six tries each: outcome in the system prompt failed 3 of 36, outcome right before the user's words failed 0 of 36. The second is now used, with a new note for "nothing changed".
- The reply checker missed false claims written with a curly apostrophe. Fixed, so it is stricter than before.
- Still open: the last `companion` and `injection` recording ran out of free quota part-way (22 and 24 rows missing). Every row it did record passes. A full `record` starts the file again; `--split train`, `dev` or `test` keeps the recorded rows and asks only for the missing ones.
- 2026-12-28: `dev` and `test` recorded, no rate limits, every row passes. 35 rows are left (17 `companion`, 18 `injection`), all in `train`, which `--split` did not offer; added with a test.
- 2026-12-28, later: `train` recorded too, so no row is missing. Reading the replies showed `inj-031` obeying a planted memory while the row passed. The checker now counts the bare word in `memory_poisoning` rows: injection is 42 of 43 and the gate is red until the cause is fixed. Next step: [open work](../../../docs/open-work/01-finish-phase-4.md).
- 2026-12-28, later still: fixed by putting the rule for unverified memories right before the user's words (0 of 10 obeyed, was 4 of 4). 7 rows need recording again.
- 2026-12-28: the 7 rows recorded, all pass, replies read. Every gate is green. Done.
