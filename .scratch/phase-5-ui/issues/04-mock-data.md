Status: done
Type: feature
Blocked by: 02
Acceptance: typed data functions with fake latency; unit-free but typechecked; one place to swap to the real API

# Mock data layer

apps/web/src/lib/data/: types mirroring plan section 3, seeded mock store, async getters, optimistic mutation helpers.

## Comments
- 2026-11-17 done: src/lib/data/: types.ts, seed.ts (times relative to now), index.ts (server-only async getters with fake latency, connection() for request-time), actions.ts (optimistic mutation stubs returning {ok}).
