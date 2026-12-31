# 11. Desktop protocol and trust

Date: 2026-12-31 · Status: accepted (owner approved the [Phase 6 spec](../../.scratch/phase-6-desktop/spec.md)). Builds on [ADR 0001](0001-hosting-and-runtime-topology.md).

## Context
The server must be able to ask a user's PC to do things, while the PC sits behind a home router and everything stays free. A mistake here lets a stranger, or a tricked AI, act on someone's computer.

## Decision
- **The PC connects out.** One WebSocket to the api; nothing is opened on the router.
- **A closed list of actions** (`budbyte_protocol.actions`), each with a risk tier. The AI picks one and fills in details. There is no "run this command".
- **Two key pairs (Ed25519).** The PC makes its own key and proves it with a fresh challenge on each connection. The server signs every order with `BUDBYTE_DEVICE_SIGNING_KEY`; the PC learns the public half when it is paired. An order names one PC, expires after 60 seconds and has an id that runs once.
- **Every signed text says what it is for**, so a connection proof can't be reused as an order.
- **The PC decides last.** Allowed folders, apps and sites live on the PC, change only there, and start empty. The server knows their names, not their paths or addresses.
- **"Running" is the PC's receipt.** A PC that fell asleep can still look connected, so an order without that receipt after 90 seconds is reported as unanswered. By then the order is void.
- **"Always allow" is as narrow as the question was:** one app, folder or site, or one use of a control. "Mute" doesn't include "set the volume".
- **Postgres holds the truth** about each request; Redis only wakes the process that has the connection.

## Consequences
- A stolen database can't command a PC: the signing key is not in it. A fully taken-over server can sign orders, but only within the PC's own lists.
- Losing or changing the signing key means pairing every PC again.
- A new action needs a release of the PC program. `PROTOCOL_VERSION` rises only when old programs would misread a message.
- Both sides share one Python package, so the messages can't drift apart.
