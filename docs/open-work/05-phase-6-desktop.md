# Phase 6: control the PC

How it works: [../desktop/README.md](../desktop/README.md). Plan: [PR A](../../.scratch/phase-6-desktop/plan-pr-a.md).

## Before PR A is merged
- [ ] **Owner:** record the `desktop` eval set again, about 40 AI calls (the first 50 are used up). The first recording scored 37 of 40; the prompt was fixed after that and 8 of 8 probes were right. Then add `desktop` back to the three lists in the `justfile` and commit the answers. Until then it is not checked in CI.
- [ ] **Owner:** hand test on the dev bot and the real PC: pair, each action, deny, let one expire, always allow lock, pause from the phone, unplug the network in the middle, sleep and wake, remove the PC. Never tried for real yet: lock, media keys, opening apps, folders and sites, pairing from Telegram.
- [ ] **Owner:** `BUDBYTE_DEVICE_SIGNING_KEY` on Render ([how](../services/render.md)).
- [ ] **Owner:** GitGuardian incident 45409665 is a false alarm (folder names in `policy.py`): mark it in their dashboard.
- [ ] **Owner:** BotFather `/setcommands`: add `pc` and `pair` ([list](../services/telegram.md)).

## Before `BUDBYTE_DESKTOP_ACCESS=all`
- [ ] The companion prompt and `/help` still say PC control is coming. A note added by code corrects it once a chat mentions the PC. Changing the prompt means recording the companion and injection sets again.
- [ ] Store apps can't be listed: only `.exe` files, because a shortcut can carry arguments.
- [ ] A PC can't remove itself from Devices: "Disconnect this PC" and the uninstaller only forget on the PC's side.

## Small things the review of PR A found (none can run something you didn't approve)
- [ ] Pause pressed on the PC can be undone for a moment if the server was just passing on an older state (`desktop/hub.py`).
- [ ] Resume from the phone while the PC is offline is lost: the PC reports its own "paused" when it connects (`connection.py`).
- [ ] PC names with invisible joining letters (some emoji, some Indic and Persian spellings) are refused when pairing (`routes/devices.py`).
- [ ] The per-address limits for pairing trust the first `X-Forwarded-For` entry, and connections that haven't proved their key aren't capped (`auth/net.py`, `desktop/hub.py`).
- [ ] The website shows "not open for your account" for any 503, also when the server is only waking up (`apps/web/src/lib/data/index.ts`).

## Next
- [ ] **PR B:** send a file, screenshot, recording, sleep, daily limits.
- [ ] **PR C:** browser jobs and Google Meet, in a separate browser profile behind a local filter ([what was measured](../../.scratch/phase-6-desktop/issues/00-spikes.md)). Ask the owner first: Claude (Anthropic) would see what is in that browser. Not tested: locked screen, Stop, saving a screenshot, Meet.
- [ ] The website's tab icon is still the Next.js default.
