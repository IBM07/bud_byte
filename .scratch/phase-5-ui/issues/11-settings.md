Status: done
Type: feature
Blocked by: 03, 04
Acceptance: providers/BYOK, quota meter, nudge prefs, devices, export/delete (danger zone with confirm)

# Settings

Route `/settings`. Files: `apps/web/src/app/(app)/settings/` (page, section, usage-, providers-, nudges-, devices-, data-section), `components/ui/dialog.tsx`.

## Comments
- 2026-11-18 done.
  - Quota as `role="meter"`; degradation ladder as an ordered list with `aria-current="step"`.
  - BYOK dialog: password input, autocomplete off, inline error with aria-invalid/aria-describedby; the key is cleared from state on close or save.
  - Nudges use native radios in fieldsets (free arrow keys); dirty-state save bar.
  - Devices: optimistic pause/remove with rollback; remove and delete-account go through `ConfirmDialog` (alertdialog, Cancel focused first).
  - `--scrim` token fixes dark-mode overlays (dialogs + More sheet).
  - e2e: `apps/web/e2e/settings.spec.ts` (6 tests). Screenshots: `docs/screenshots/phase-5/settings-*.png`.
