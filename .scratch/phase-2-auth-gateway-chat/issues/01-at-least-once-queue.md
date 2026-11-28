Status: open
Type: feature
Acceptance: worker crash mid-job -> job redelivered by reaper; integration test with BLMOVE

# At-least-once job delivery

From Phase 1 retro #6. Use BLMOVE into a per-worker processing list, ack on success, reaper re-queues stale items.

## Also covers (from PR #5 review, 2026-11-28)
- On graceful shutdown the worker pushes a job taken after `stop` back to the front of its lane (`_return_job`). If that LPUSH fails (Redis down), the job is lost. With BLMOVE into a processing list the job stays owned there until acked, so a failed return is recovered by the reaper. Remove `_return_job` once the processing list lands.
