Status: open
Type: feature
Acceptance: after pressing Start in Telegram on a desktop browser, the user ends up on the signed-in BudByte tab with no leftover "Start bot" page (checked by hand in Brave and Chrome); if the tab cannot be closed, the copy tells the user to come back to BudByte; auth e2e covers it

# Close the leftover Telegram tab after web sign-in

## What happens today (battle test, 2026-12-05)
- **Open Telegram** on the sign-in card opens `t.me/<bot>?start=login_<code>` in a new tab (since 2026-12-05 the page first shows the number to match).
- After the user presses Start, the BudByte tab signs in by itself, even while hidden.
- The `t.me` tab is Telegram's own page. It keeps showing **Start bot**, so it looks as if sign-in failed. The owner read it that way.

## Proposed change
- The **Open Telegram** link in `apps/web/src/app/(auth)/sign-in/sign-in-form.tsx` keeps no handle on the new tab. Open the tab with `window.open` while keeping a handle, clear its `opener` before it navigates, and close it when the poll returns `done`.
- Unverified: whether `t.me` response headers cut the handle, and which tab Brave and Chrome focus after the close. Check both first.
- Copy fallback on the waiting card and in the bot's "Signed in on the web" reply: come back to your BudByte tab; the Telegram page can be closed.
- Phones navigate in the same tab, so they are not affected by the close.

## Comments
