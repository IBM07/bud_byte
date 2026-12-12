Status: done
Type: feature
Blocked by: 04
Acceptance: per-chapter screenshots ch5-ch9; Approve button works by click and keyboard and announces; logo crossfade has no visible jump

# P4: chapters 5-9

Phone portal + DOM Phone handoff, highlighter wipe, scrap uncrumple, recall board + 4 feature cards, nudge, walk-out split + clickable Approve, golden hour + done tick, diorama pull-back -> logo -> CTA.

## Comments
- 2026-12-09 built. Owner bug fixed first: board cards covered the wall clock → `BOARD_SLOTS` (office.ts) is a 4x3 grid right of the clock; only 12 cards return (slot 0 is the real "call Sam" note, which flies up from the desk: `scrap` phase 4→5). New tested tracks: `away`, `buzz`, `form`, `ticks`, `heroTick` (lands on ch8.done), `plane2`, `badge`. ch5: phone face (`props/phone-screen.ts`, ungraded: a screen shows its own light) and the camera dives into it; the crumpled note smooths out with the wipe. ch7: nudge on the buzzing phone; Alex stands and walks out the door (path avoids Priya's desk, hidden past the wall) and back in for ch8; the PC (clutter.ts) fills in the viewing form, waits ("Waiting for Alex's OK…"), then "Sent ✓". Approve is now a real button (owner rec #4): `phone.tsx` ApprovalControl + polite status; `story-store` approval state; the 3D monitor follows it; scrolling past `ch7.approve` (moved to 0.755, chats now complete by 30% of their panel so there's time to tap) approves for the visitor. ch8: lime badge on Alex, phone call, right-invoice plane with a lime tag, done ticks (`props/ticks.ts`, bouncy). ch9: Alex waves during the pull-back. Cut per spec §10 order: the 3D logo morph (plain pull-back kept) and ch7 split screen (sequenced shots instead). 52 unit + 61 e2e.
- 2026-12-10 (full-page rework): the "picture box" these chapters were built for is now an invisible free region inside a fixed full-bleed canvas (lens shift, `lensFor`). Chapter shots are unchanged in intent; the story's last shot is the epilogue's first key. Approve is still a real button; ch7's monitor and the epilogue's how-3 reuse the same approval state. See `07-full-page.md`.
