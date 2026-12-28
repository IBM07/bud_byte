Status: done
Type: feature
Blocked by: 03
Acceptance: signature tests with signed fixtures

# T4 Signed POST /internal/tick

Spec: [../spec.md](../spec.md), section T4 and the amendments.

## Comments
- 2026-12-27: built with the standard library only. The address check uses the request Host, so no extra setting is needed. The QStash schedule and keys are owner steps (docs/services/upstash.md).
