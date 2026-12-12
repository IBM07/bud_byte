# Pending (started, not finished)

| Item | State | Details |
|---|---|---|
| Sentry on production | Not set up (optional) | [../services/render.md](../services/render.md), [../services/observability.md](../services/observability.md) |
| Separate production Redis | Must be done before real users | [../services/upstash.md](../services/upstash.md) |
| Dev database without production data | Must be done before real users: Neon `dev` is a full copy of production today; rebuild it schema-only (stamped with production's revision) or as a separate project | [../services/neon.md](../services/neon.md), Dev branch |
| Phase 5 ticket 14 (quality pass) | Open | Owner picks timing: now or Phase 8 |
| Landing polish (optional) | Status: [current-phase.md](current-phase.md) | Jagged phone edges, reduced-motion control bar, dark-mode sticky notes, Lighthouse re-run: [known-issues.md](known-issues.md), `.scratch/landing-3d-story/issues/08-caption-bar-and-review.md` |
| Secret-scan false positive on `main` | Open | `.gitleaksignore` entry for `test_logging.py` ([known-issues.md](known-issues.md)) |
