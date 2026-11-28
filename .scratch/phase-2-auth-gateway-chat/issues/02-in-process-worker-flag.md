Status: done (2026-11-29, pulled forward for the Render deploy)
Type: chore
Acceptance: BUDBYTE_INPROCESS_WORKER=true runs the worker loop inside the api process (Render fallback)

# In-process worker flag

From Phase 1 retro #7.

## Done
- `Settings.inprocess_worker` (`BUDBYTE_INPROCESS_WORKER`, default false); requires a bot token.
- The api lifespan starts `run_worker` as a task and on shutdown sets stop (ends an idle wait at once), gives a running job 20 s, then cancels.
- A worker crash is logged and sent to Sentry; the api keeps serving (`/readyz` doesn't cover the worker yet: add a heartbeat check if it matters).
- Tests: `services/api/tests/test_inprocess_worker.py`.
