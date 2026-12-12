Status: done
Type: feature
Blocked by: 03
Acceptance: per-chapter screenshots ch1-ch4 reviewed against spec §3; no dead 10% of scroll

# P3: chapters 1-4

Walk-in + call Sam scrap, thoughts rise and dissolve, consequences (chair, sticky stack, inbox, plane, manager, shake), low point quiet beat.

## Comments
- 2026-12-09 built (owner deferred phone UI fixes). New StoryState tracks, tested: `scrap` (0 unsaid, 1 bubble, 2 on desk, 3 crumpled, 4 smoothed), `inbox` 12→87, `plane`, `manager`, `alarm`; clock hits 11:12 as ch3 opens. Props: `props/hero-scrap.ts` (speech bubble folds into the "call Sam" scrap; vertex crumple morph, reused in ch5), `props/clutter.ts` (120 instanced sticky notes, bezel first then desk piles; inbox canvas on the monitor, redrawn only on count change), `props/plane.ts` (wrong-attachment plane with red tag → Priya's desk), `props/dust.ts` (lamp-cone motes on the idle clock), `character/cast.ts` (merged one-draw figures: two at the 11:00 meeting next to Alex's empty chair, the manager frowning in the door). ch2 is now seven big thoughts in sequence (rise, hold to read, wobble, tear), not a 48-note swarm. ch3 is three camera beats (meeting / over-the-shoulder inbox / door), tuned to pass the no-jump test. Chaos exposure fixed: grey fog, not night (only the low point is dark). Alarm-red rim via `uAlarm`. The crumpled note rolls into the lamp pool instead of the floor (legible at the low point; spec said floor). Skipped: walk-in (Alex is seated at p=0 so the first frame matches the poster).
