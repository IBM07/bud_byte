# Changelog

Newest first. One entry per increment.

## 2026-11-17
- **Phase 5 increment 3 (ticket 06, Chat):** conversation with day separators and channel labels, instant send, streamed replies, editable "To-do" / "Remembered" chips (corrections will feed the self-improving loop), suggestions. Fixed: mobile chip overflow and composer gap, skip link peeking, a flaky smoke-test locator. Checks: lint, typecheck, build, Playwright 14/14 (smoke repeated 18/18), screenshots updated.
- **Phase 5 increment 2 (ticket 05, Today):** greeting, approvals callout, "Where you left off" card with the highlighter, today's to-dos with instant check-off, a celebratory tick and Undo, "Just remembered". Added shared Toast, TodoRow, EmptyState, error screen. Fixed: highlighter on wrapped text, preview times in the wrong timezone, lower-cased names. Checks: lint, typecheck, build, Playwright 10/10, screenshots in `docs/screenshots/phase-5/`.
- **Phase 5 increment 1 (tickets 01-04):** design system (`design-system/budbyte/MASTER.md`), tokens and theme (light/system/dark), motion tokens, core components, app shell with 7 routes and mobile bottom bar, typed preview-data layer. Checks: lint, typecheck, build, Playwright 7/7, screenshots light/dark/desktop/mobile with no console errors.
- Added `docs/status/` (this folder): one status file per concern.
- Started Phase 5 (UI) on branch `feat/phase-5-ui`; spec and 14 tickets in `.scratch/phase-5-ui/`.

## 2026-11-15
- Phase 1 Foundations finished and pushed; PR #1 opened; CI green (33 tests incl. integration, Docker build).
- Fixes: blank env values, test isolation from `.env`, setup-uv pin, compose password from env.
- Guardrail hook: normal pushes ask for approval.
