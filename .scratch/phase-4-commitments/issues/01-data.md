Status: done
Type: feature
Blocked by: 00
Acceptance: unit and integration tests; just check

# T1 Data: migration 0004, models, store, repeats

Spec: [../spec.md](../spec.md), section T1 and the amendments.

## Comments
- 2026-12-27: built. Migration 0004, models, store, repeats. Added beyond the spec: `next_id` (reopening a repeat removes the occurrence it created) and `nudge_settings.next_checkin_at` (a restart cannot skip a check-in). Integration tests run in CI.
