Status: open
Type: chore
Acceptance: Lighthouse (mobile) Performance >= 95 on /today with real API data, or a recorded decision to accept the score

# Re-measure Lighthouse on /today with real data

Carry-over from Phase 5 ticket 14 (2026-11-29). The owner accepted /today at Performance 92 (production, preview data) until the screens load real data.

- Cause: the page's largest text, the "Where you left off" summary (~34,700 px² on a phone), arrives in streamed `<Suspense>` content. It paints after the JS, and Lighthouse's slow-4G model charges all the JS to LCP. Details: `docs/status/known-issues.md`.
- /settings had the same problem and was fixed with a static header description larger than any streamed text (`PageHeader` outside Suspense). A one-line intro can't do that on /today; it would need a paragraph of ~180 characters.
- Options when real data lands: a faster first byte for the Today data; render the summary without the Motion `opacity: 0` entrance (it waits for hydration); or accept and record the decision.
- How to run: `npx -y lighthouse@13.6.0 https://budbyte.vercel.app/today --chrome-flags="--headless=new"` (Vercel preview URLs are login-protected).
