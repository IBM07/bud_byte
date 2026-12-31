# BudByte

A memory-first buddy agent that remembers, follows up and acts for forgetful people, reachable from Telegram, web and (later) a desktop daemon.

## Language

### People and access

**User**:
One person with one BudByte account and one conversation, whichever channel they use.
_Avoid_: Customer, member, profile

**Identity**:
A way a User proves who they are (a Telegram id, later an email). A User has one or more.
_Avoid_: Login, account

**Session**:
A signed-in browser's server-side record, referenced by the `bb_session` cookie. Only an HMAC of its token is stored.
_Avoid_: Token, JWT

**Login code**:
A single-use, short-lived random code that connects a web page to a Telegram bot confirmation. Stored hashed in Redis.
_Avoid_: OTP, magic code

**Key prefix**:
The string (`prod:` or `dev:`) put in front of every Redis key so environments sharing one Redis cannot touch each other's data.
_Avoid_: Namespace

### Conversation

**Channel**:
Where a message came from or goes to: `telegram` or `web`.
_Avoid_: Platform, client

**Thread**:
The one running conversation of a User (`user:{user_id}`), shared by all Channels.
_Avoid_: Chat, session

**Turn**:
One message in a Thread, from the user or from the buddy, tagged with its Channel.
_Avoid_: Exchange

### LLM gateway

**Chain**:
The ordered list of Steps tried for a task, per Tier, defined in `chains.yaml`.
_Avoid_: Pipeline, waterfall

**Step**:
One `provider/model` entry in a Chain.
_Avoid_: Hop, candidate

**Tier**:
How much LLM a request may use right now: `full` (full Chain), `small` (small models), `no_llm` (templates and search only), `queued` (try later).
_Avoid_: Mode, level

**Credit**:
One unit of a User's daily shared-budget LLM allowance (`BUDBYTE_USER_DAILY_CREDITS`).
_Avoid_: Token (that means LLM tokens), quota

**Headroom**:
How much shared free-tier capacity is left across a Chain's Steps, from 0 to 1. It scales every User's Credits.
_Avoid_: Capacity, budget

**Lane**:
A priority class for work: interactive, nudge, ingest, eval. Higher Lanes are served first and degrade last.
_Avoid_: Queue, priority

**BYOK**:
Bring your own key: a User's own provider key, tried first and exempt from the Credit cap.
_Avoid_: Custom key

**Cooldown**:
The short period a Step is skipped after it returns 429.
_Avoid_: Backoff, ban

### Memory

**Memory**:
One durable fact BudByte saved about a User (a person, preference, place, routine or fact). Deleted only when the User forgets it.
_Avoid_: Note, entry, record

**Strength**:
How fresh a Memory is, from 0.05 to 1, computed on read from salience, recall count and age. It ranks; it never deletes. Pinned Memories are always 1.
_Avoid_: Score, decay value

**Salience**:
How much a Memory matters, 0 to 1, set when it is saved. It lengthens the half-life of Strength.
_Avoid_: Importance, weight

**Recall**:
Looking up the Memories relevant to a message (vector plus keyword search). Each Recall resets a Memory's age.
_Avoid_: Retrieval, lookup

**Ambient recall**:
The Recall on an ordinary chat turn, gated so only Memories the message is about reach the buddy (small talk gets none). See ADR 0008.
_Avoid_: Auto-recall, background memory

**Rerank score**:
How relevant one Memory is to one message, 0 to 1, from the cross-encoder. Ambient recall keeps Memories at or above `AMBIENT_MIN_SCORE`.
_Avoid_: Similarity (that is the vector cosine)

**Supersede**:
Replace a Memory with a newer one that corrects it (the old row stays, marked, and is no longer found).
_Avoid_: Overwrite, update

**Trust**:
Whether a Memory came from the User's own words (`trusted`) or from forwarded or other outside text (`untrusted`). Untrusted text never replaces a trusted Memory or feeds a Profile proposal.
_Avoid_: Verified

**Episode**:
One stretch of conversation, closed lazily when a message arrives after a quiet gap. It has a title, summary and open threads, and answers "Where was I?".
_Avoid_: Session (that means a login), thread

**Profile**:
The User's editable markdown note about themselves.
_Avoid_: Bio, settings

**Profile proposal**:
A pending change to the Profile drafted by BudByte from trusted Memories. The User applies or dismisses it.
_Avoid_: Suggestion, auto-update

### Follow-through

**Commitment**:
Something the User said they would do, with or without a due time. Shown to users as a "to-do".
_Avoid_: Task, reminder

**Nudge**:
The one message BudByte sends when a Commitment falls due.
_Avoid_: Notification, alert, reminder

**Check-in**:
The daily morning message: what is due today or overdue, plus one quiet undated Commitment. Not sent when there is nothing to say.
_Avoid_: Digest, summary

**Quiet hours**:
The User's local time window in which no Nudge is sent; one that falls due inside it waits for the end.
_Avoid_: Do not disturb

**Repeat**:
A Commitment's rule (daily, weekdays, weekly, monthly). Completing it creates the next one.
_Avoid_: Recurrence (code only), schedule

**Due index**:
The Redis sorted set of what fires when. A rebuildable copy: Postgres is the truth.
_Avoid_: Queue, scheduler table

### Desktop

**Device**:
A Windows PC paired with one User, running the BudByte program. Shown to users as "computer" or by its name.
_Avoid_: Client, machine, agent

**Desktop action**:
One request for a Device to do one thing from the closed list, from asked to finished.
_Avoid_: Command, task, job

**Approval**:
The User's yes or no to one Desktop action. It covers exactly what was shown and expires.
_Avoid_: Permission, consent

**Grant**:
A standing yes ("Always allow") for one low-risk Desktop action on one Device: this app, this folder, this site, or this one use of a control ("mute" does not include "set the volume").
_Avoid_: Rule, whitelist

**Order**:
The signed, short-lived message that tells a Device to carry out one approved Desktop action.
_Avoid_: Command, instruction

### Quality

**Golden set**:
A fixed list of inputs with expected outcomes for an agent task, used to detect regressions.
_Avoid_: Test data, fixtures

**Cassette**:
A recorded set of LLM responses keyed by request digest, so evals replay without keys or network.
_Avoid_: Mock, snapshot

**Gate**:
A minimum metric (for example route accuracy) in `evals/gates.yaml` that CI must meet.
_Avoid_: Threshold, check
