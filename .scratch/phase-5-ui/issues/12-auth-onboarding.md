Status: done
Type: feature
Blocked by: 02
Acceptance: sign-in (Telegram + email, not wired), 4-step onboarding with shared-element progress

# Sign-in and onboarding

Route `/sign-in` and `/onboarding`. Files: `apps/web/src/app/(auth)/` (layout, sign-in/, onboarding/), `lib/nudge-options.ts`.

## Comments
- 2026-11-19 done.
  - Sign-in: Telegram and email, inline email validation, "sent" state. Preview note says nothing is wired. Real flows arrive in Phase 2 (Telegram Login widget, magic link).
  - Onboarding: 4 steps, shared `layoutId` ring plus filling connector lines, direction-aware slide, focus to heading, live "Step n of 4". Disclosure checkbox is required (matches PRIVACY plan: data stored, free providers may train).
  - No route guard yet: `/today` etc. open without signing in. That arrives with sessions in Phase 2.
  - e2e: `apps/web/e2e/onboarding.spec.ts` (4 tests). Screenshots: `docs/screenshots/phase-5/signin-*.png`, `onboarding-*.png`.
