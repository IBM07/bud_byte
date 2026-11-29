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
