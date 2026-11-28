Status: done (2026-11-29, pulled forward for the Render deploy)
Type: chore
Acceptance: BUDBYTE_INPROCESS_WORKER=true runs the worker loop inside the api process (Render fallback)

# In-process worker flag

From Phase 1 retro #7.

## Done
- `Settings.inprocess_worker` (`BUDBYTE_INPROCESS_WORKER`, default false); requires a bot token.
- The api lifespan starts `run_worker` as a task and on shutdown sets stop (ends an idle wait at once), gives a running job 20 s, then cancels.
- The worker is supervised: a crash is logged, sent to Sentry, and the loop restarts with backoff (1 s doubling to 30 s).
- `/readyz` gets a `worker` check (error while the loop is down).
- A job whose handler is cancelled at the end of the shutdown grace goes back to the front of its lane.
- Tests: `services/api/tests/test_inprocess_worker.py`.
