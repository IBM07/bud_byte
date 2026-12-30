# Retro: Phase 4 (commitments and nudges)

2026-12-30. Live since 2026-12-28 (PR #21). Three rounds of fixes followed: PR #23, PR #24 and round 3.

| What happened | Why | Fix |
|---|---|---|
| 34 issues were found on the live site in three days | Browser tests use a mock api and evals check single replies. Nobody had used the whole product for a day before the deploy | A hand test on the dev bot and local web before each deploy, and a short live list after it. All in `docs/open-work/production-issues.md` |
| The buddy promised, denied or claimed things that weren't true (reminders, deletions, export): issues 1, 4, 19, 23, 29 and 32 | The prompt forbade it, but a model doesn't always follow a prompt | Code writes the reply when it knows the facts: `held_reply`, `forget_reply.py`, `app_reply.py`. **Rule:** a reply about what the app did or can do comes from code |
| Changing one setting left reminders behind, three times (quiet hours, resume, check-in off) | Each fix handled one setting. A held reminder depends on all of them | `missed_since` and `holds_less` in `nudges/changes.py` cover all settings, with a test for each. A new setting needs a line there |
| Pages showed old data until a reload, on five screens | Next keeps visited pages alive, and each screen copied its data once with `useState` | `useFresh` and `mergeFresh`; rule added to `docs/agents/ui.md` |
| A fixed word list missed ordinary words ("alright", "right") | The list held only the words of the first report | The meaning is taken from the shape of the sentence too (`ends_pointing`) |
| The issue lists were partly out of date: finished things listed as open, in four files | The same fact was kept in several lists | Lists corrected on 2026-12-30. One home per fact: status files link to `docs/open-work/`, they don't repeat it |
| Eval recordings used up the live app's free AI limit | Same accounts, and separate ones are not allowed | Ask first, record only what changed. Still open, the owner decides |
| The full browser suite gives different timeouts on each run on this PC | Several servers and browsers on a slowed-down processor | Tests wait until a page can be used (`ready` in `e2e/fixtures.ts`). Trust CI for the full run; a failure that passes alone is noted, not ignored |
| Lint failed on Playwright's own report folder again (also in retro 03) | The ignore entry was suggested but never added | `playwright-report/` and `test-results/` are ignored in `eslint.config.mjs` |

Won't fix: "remember my X" when nothing new is found (issue 31, parked by the owner).
