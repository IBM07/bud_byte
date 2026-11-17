# Urgent

Ordered: most urgent first.

1. **Merge PR #1 (Phase 1).** CI is green. The only red check is GitGuardian flagging an old, local-only compose password, which is a false positive. Mark it as a false positive in the GitGuardian dashboard, then merge. Phase 5 is stacked on that branch, so merging keeps later PRs small.
2. **PR #1 review comments (24+).** Sourcery and CodeRabbit comments are not triaged yet. Claude will triage them; any fixes get pushed only with your approval.

Nothing else is urgent. The account and key setup in [blocked-on-user.md](blocked-on-user.md) matters, but it doesn't block the UI work.
