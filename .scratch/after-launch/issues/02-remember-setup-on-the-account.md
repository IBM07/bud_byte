Status: open
Type: feature
Acceptance: a user who finished setup once goes straight to Today when signing in from a new browser or device; API test and e2e cover both a new and a returning user

# Remember "setup done" on the account

## What happens today (battle test, 2026-12-05)
- Whether setup is done is kept per browser (`bb_onboarded` in `localStorage`, `apps/web/src/lib/telegram-login.ts`).
- A returning user signing in from another browser gets the setup screens again.
- The setup choices (tone, quiet hours) are not saved on the server either: `completeOnboarding` in `apps/web/src/lib/data/actions.ts` is still a mock.

## Proposed change
- Store it on the user (migration), expose it on `/me`, add an endpoint to complete setup, run `just gen`.
- `finish()` in the sign-in form redirects from the server value.
- If an earlier phase already stores nudge preferences by then, build on that and close what it covers.

## Comments
