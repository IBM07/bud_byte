Status: open
Type: feature
Blocked by: 09 (API contract only; can start from the spec)
Acceptance: e2e (mock API extended): sign-in deep link + polling -> /today; signed-out redirect; chat streams tokens and shows the tier; settings BYOK save/remove and linked accounts; screenshots in both themes, desktop and mobile; no console errors; lint/typecheck/build green

# Web app on the real API
Read docs/agents/ui.md, apps/web/AGENTS.md and node_modules/next/dist/docs before writing any Next code.

- Move these from mocks to the API, per "Web" in ../spec.md: sign-in, the onboarding Telegram step, chat, and settings (account, providers, usage).
- Keep the function signatures in src/lib/data.
- Add the proxy.ts guard.
- Extend e2e/mock-api.mjs with the new routes, including an SSE route.
- Show the "Preview data" badge only where mocks remain.
