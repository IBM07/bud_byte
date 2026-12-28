Status: done (2026-12-27)
Type: feature
Blocked by: 09
Acceptance: e2e, screenshots in both themes; gaps 1 to 4; settle PR #11 first

# T10 Real data on To-dos, Today, Activity, Settings, onboarding; chips

Spec: [../spec.md](../spec.md), section T10 and the amendments.

## Comments
- 2026-12-27: gaps 1 to 4 done. The approvals count is gone from the nav as well as from Today until Phase 6.
- PR #11 (UI quality pass) is still open and conflicts; this ticket went ahead without it. Decide there: rebase or close.
- Not built: chips for new memories. The reply's memory actions also carry things that may be deleted, so the Forget/Keep buttons stay.
- The chat chip edits the title, day and time. A repeat is edited on the To-dos page.
- Found in testing and fixed: the board stuck out sideways on a 360 px phone; the Day field cut off the year; browser tests sometimes matched streamed content twice (`e2e/fixtures.ts` now waits for it to settle), which was the flaky settings test in CI.
