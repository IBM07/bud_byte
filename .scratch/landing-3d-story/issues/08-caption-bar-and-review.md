Status: done
Type: feature
Blocked by: 07
Acceptance: one card at a time in a bottom band (30% / 34% phones / 45% tall) at six screen shapes with the control on the card covering no text (e2e/story-layout.spec.ts); owner review items fixed; code review findings fixed with tests; CI green; live page checked on desktop and phone

# P7: caption bar, owner review, code review, release (2026-12-11 and 12)

Plan: approved 2026-12-11 (bottom caption bar). Docs: `docs/frontend/landing.md`, ADR 0006 (amended), `docs/status/changelog.md` 2026-12-12.

## Built
- **Caption bar** (owner: "let the people enjoy the scenery"): `--cap` band, sticky `dock` per panel and station, two-column cards from `md`, trust three across, FAQ two across, fixed-height chat thread, `--bar-top` from the fader, one horizontal chapter control, full-width `[data-picture]`, shots re-measured, stills re-rendered.
- **Owner review 1** (two screenshots): two phone frames fixed (ch3 rest 0.27 -> 0.25, new test that ch3 rests on a held shot with Alex in it; ch5 entrance left, see known issues); nav restyled (logo chip, GitHub chip, solid "Try it", no pill: "don't overdo it"); tape patch removed from all four card kinds and its CSS. Mobile speed scare: an A/B rebuild of the old version on the same PC gave median 92 vs 92.
- **Props** (another session, overnight 2026-12-12, after checkpoint commit `2055812`): Alex's accessories, task chair, laptop, desk and room props, `colored.ts`, tests.
- **Owner review 2** (screenshot of the clock): clock moved inside the memory board; lamp shade, light pool and dust aimed at the desk in front of the monitor (`OFFICE.lampAim`), floor spill dimmed; `props/layout.ts` + `layout.test.ts`.
- **Release:** merged `main` (Phase 2) into the branch (one backlog conflict, both lines kept); `/code-review` medium found 10 issues, all fixed test-first (`story-robustness.spec.ts`, `screen-key.test.ts`, chapters/device-tier tests); security pass (client-only) clean; LAN IP removed from the morning report; PR #13 squash-merged as `bbc86b8` on the owner's go-ahead.

## Verified
- 139 unit, 116 e2e (CI mode, 2 workers), lint, types, personal-email check. PR CI all green; Vercel deployed; Render redeployed the same commit and `/readyz` ok.
- The live site (`docs/services/vercel.md`) at 1440x900 and 390x844 in real Chrome: 3D reached its first frame, 0 console errors, "Try it" -> sign-in.

## Left (see `docs/status/known-issues.md`)
- Lighthouse not re-run on the merged build.
- Jagged 3D edges on phones; reduced-motion control bar overlaps text on phones; dark-mode sticky notes black; trust card scrolls at 844x390; ch5 Alex briefly cut.
- Phone chat UI (`phone.tsx`) still deferred by the owner.
