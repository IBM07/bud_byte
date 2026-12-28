Status: done
Type: feature
Blocked by: 01
Acceptance: claim, ticker and reconcile tests

# T3 Scheduler: due index, ticker, reconcile

Spec: [../spec.md](../spec.md), section T3 and the amendments.

## Comments
- 2026-12-27: built. Due index, 60 s ticker, reconcile, CommitmentService (transaction, then index). An idle tick costs one Redis command. A failed index write triggers a rebuild at the next tick.
