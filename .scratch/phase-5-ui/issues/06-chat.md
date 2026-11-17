Status: done
Type: feature
Blocked by: 03, 04
Acceptance: optimistic send, mock streaming reply, editable memory/commitment chips, empty + error states

# Chat

## Comments
- 2026-11-17 done: route /chat. Day separators, user bubbles, BudByte replies with logo, channel ("via Telegram"), optimistic send with rollback, typing dots, word-by-word streamed reply (preview: src/lib/data/mock-reply.ts, replaced by the API stream in Phase 2), captured chips (to-do / remembered) with highlighter, editable in a popover (Save / Forget with Undo), suggestions, Enter to send. Mobile: composer docks on the tab bar, chips truncate. e2e/chat.spec.ts (4).
