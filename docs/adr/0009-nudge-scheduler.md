# 9. Nudge scheduler: Redis due index and a keep-awake tick

Date: 2026-12-27 · Status: accepted (owner decision 2026-12-16). Builds on [ADR 0001](0001-hosting-and-runtime-topology.md).

## Context
- Nudges must arrive within about a minute of the due time.
- Render free sleeps after 15 idle minutes and has no cron. Neon free has about 100 compute-hours a month, so nothing may poll Postgres.
- Everything must stay free, with no card.

## Options
| Option | For | Against |
|---|---|---|
| Poll Postgres every minute | Simple | Keeps Neon awake all month; over the free hours |
| One QStash message per nudge | Exact timing | Every edit must cancel and re-create a message; daily message cap |
| GitHub Actions cron | Free | Often many minutes late |
| **Redis due index + in-process ticker, QStash keep-awake** | Cheap, on time, easy to rebuild | Uses about 744 of Render's 750 free hours |

## Decision
- A Redis sorted set holds what is due when. The worker checks it every 60 s and touches Postgres only when something is due.
- Taking an entry off the set and queueing its job is one Redis transaction, so a crash cannot lose it.
- Postgres is the truth. The set is written after the commit, and rebuilt from Postgres at worker start and once a day.
- QStash calls a signed `POST /internal/tick` every 10 minutes. It keeps Render awake and also dispatches what is due.
- A nudge more than 2 hours late goes into the next check-in instead of being sent stale.

## Consequences
- About 43k more Redis commands a month, on top of about 147k (500k free).
- Only one always-on service fits in the Render workspace.
- Telegram's cold start goes away.
- If QStash stops, the server sleeps and nudges wait for the next request; late ones reach the check-in.
