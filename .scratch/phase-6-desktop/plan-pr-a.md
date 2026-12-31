# Phase 6, PR A: connect and approve. Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pair a Windows PC, ask for a safe action on Telegram or the web, approve it, and have the PC do it and report back.

**Architecture:** A tray program holds one WebSocket to the api. Postgres stores every request; a Redis publish wakes the process that holds the connection. Orders are signed by the server and checked again on the PC against its own lists.

**Tech Stack:** FastAPI WebSocket, SQLAlchemy, Redis pub/sub, Ed25519 (`cryptography`), pydantic, `websockets`, `httpx`, `pystray`, tkinter, PyInstaller, Inno Setup, Next.js.

**Spec:** [spec.md](spec.md)

## Global Constraints
- PR A ships these actions only: `status`, `find_file` (T0); `lock`, `volume`, `media`, `open_app`, `open_folder`, `open_site` (T1). Everything else answers "not yet" or "I don't do that".
- Replies about what the PC did come from code, never from the AI.
- Forwarded text never starts an action. An approval expires after 10 minutes, an order after 60 seconds.
- Heartbeats never touch Postgres. Presence: Redis key, refreshed every 300 s, expires after 660 s.
- Limit: 60 actions an hour per user. `BUDBYTE_DESKTOP_ACCESS` is `admin` or `all`, default `admin`.
- Never log file names, paths, prompts, codes or keys.
- Allowed folders, apps and sites start empty and change only on the PC.
- Python 3.12, pyright strict, ruff, no sleeps in tests. Every Redis key goes through `RedisKeys`. Windows-only packages carry `sys_platform == 'win32'`.
- Never boot a local api before checking its database is the dev branch (`CLAUDE.md`).
- Ask the owner before adding packages, recording evals, merging or deploying.

## Review Focus
1. The PC goes to sleep between the approval and the order: the user is told it didn't run, and it doesn't run on waking (Task 3, Task 5).
2. The PC clock is wrong by minutes: the PC reports "clock is off" instead of failing silently (Task 5).
3. Two PCs are paired and the message names neither: BudByte asks which one (Task 6).
4. Names with accents, spaces, or Hindi and Arabic letters work in lists, buttons and search (Task 5, Task 6).
5. The server redeploys while an action runs: the result still arrives, once (Task 4, Task 5).

---

### Task 1: Shared protocol

**Files:**
- Create: `packages/protocol/pyproject.toml`, `packages/protocol/src/budbyte_protocol/{__init__,actions,messages,signing}.py`, `packages/protocol/tests/test_{actions,signing}.py`, `docs/adr/0011-desktop-protocol.md`
- Modify: root `pyproject.toml` (workspace member, pytest and pyright paths, ruff excludes `packages/api-client` instead of `packages`), `infra/Dockerfile`, `.dockerignore`, `services/api/pyproject.toml`, `GLOSSARY.md` (Device, Desktop action, Approval, Grant)

**Interfaces (produces):**
- `Action`: pydantic union discriminated on `kind`: `Status`, `FindFile(query)`, `Lock`, `Volume(op: "mute"|"unmute"|"set", level: int|None)`, `Media(op: "play_pause"|"next"|"previous")`, `OpenApp(name)`, `OpenFolder(name)`, `OpenSite(name)`
- `TIER: dict[str, int]`; `tier_of(action: Action) -> int`
- `Order(id: UUID, device_id: UUID, action: Action, issued_at: datetime, expires_at: datetime)`; `SignedOrder(payload: str, signature: str)`
- `sign_order(key: Ed25519PrivateKey, order: Order) -> SignedOrder`; `open_order(key: Ed25519PublicKey, signed: SignedOrder, *, device_id: UUID, now: datetime) -> Order`, raising `BadSignatureError`, `WrongDeviceError`, `ExpiredError`
- Messages: `Hello(protocol: int, app_version: str, device_id)`, `Challenge(nonce)`, `Proof(signature)`, `Catalog(apps, folders, sites: list[str], locked: bool)`, `OrderMessage(order: SignedOrder)`, `Progress(order_id, state: "running")`, `Result(order_id, ok: bool, code: str, data: dict)`, `Paused(paused: bool)`; `PROTOCOL_VERSION = 1`

- [x] **Step 1: Write failing tests:** every `kind` has a tier; `tier_of(Lock()) == 1`, `tier_of(FindFile(query="x")) == 0`; an unknown `kind` fails validation; a sign/open round trip returns an equal order; one changed payload character raises `BadSignature`; another device id raises `WrongDevice`; `now == expires_at` raises `Expired`.
- [x] **Step 2:** `uv run pytest packages/protocol -q`. Expected: import errors.
- [x] **Step 3:** Implement. The signature covers the exact `payload` text, so nothing is re-serialised before checking.
- [x] **Step 4:** The same command passes, then `just lint` and `just typecheck`. The Docker build is checked in CI.
- [x] **Step 5:** Commit `feat(protocol): signed desktop orders`.

### Task 2: Tables, store and state changes

**Files:**
- Create: `services/api/src/budbyte_api/migrations/versions/0005_desktop.py`, `services/api/src/budbyte_api/desktop/{__init__,store}.py`, `services/api/tests/test_desktop_store.py`, `services/api/tests/test_desktop_integration.py`
- Modify: `models.py`, `account/export.py` (`computers.json`; hide `public_key`), `nudges/activity.py` and `routes/activity.py` (optional `tier`)

**Interfaces (produces):**
- `Device`: id, user_id, name, public_key, paused, paired_at, last_seen_at, revoked_at, catalog JSONB
- `DesktopAction`: id, user_id, device_id, kind, args JSONB, summary, detail, reason, tier, status, channel, chat_id, message_id, requested_at, expires_at, decided_at, sent_at, finished_at, result_code
- `DesktopGrant`: user_id, device_id, kind, target; unique on all four
- `move(db, action_id: UUID, *, user_id: UUID, to: Status, now: datetime) -> DesktopAction | None`: one `UPDATE ... WHERE status IN (allowed)`; None means it was too late
- `ALLOWED: dict[Status, frozenset[Status]]`: which earlier states each state may follow
- `create`, `pending(db, user_id, now)`, `sendable(db, device_id, now)`, `expire_old(db, user_id, now)`, `granted(db, user_id, device_id, kind, target) -> bool`

- [x] **Step 1: Failing unit tests:** `ALLOWED` never leads out of `done`, `failed`, `unknown`, `denied`, `expired` or `cancelled`, except `unknown -> done|failed` (a late report from the PC). The existing export-coverage and cascade tests now fail for the new tables.
- [x] **Step 2: Failing integration tests (run in CI):** two simultaneous approvals give one row and one None; another user's id gives None; approving after `expires_at` gives None; deleting the user removes all three tables' rows.
- [x] **Step 3:** Implement. The migration only adds things.
- [x] **Step 4:** `uv run pytest services/api/tests/test_desktop_store.py services/api/tests/test_models.py services/api/tests/test_account.py -q` passes.
- [x] **Step 5:** Commit `feat(desktop): tables and state changes`.

### Task 3: Pairing, approvals and policy (server)

**Files:**
- Create: `desktop/{pairing,policy,service,replies}.py`, `routes/devices.py`, `services/api/tests/test_desktop_{pairing,service,routes}.py`
- Modify: `settings.py` (`device_signing_key: SecretStr | None`, `desktop_access: Literal["admin","all"] = "admin"`), `redis_keys.py` (`pair_code`, `device_online`, `device_wake`, `desktop_rate`), `main.py`, `infra/render.yaml`

**Interfaces:**
- Consumes: Task 1 types, Task 2 store
- Produces:
  - `DesktopService.request(user, device, action, *, channel, reason, chat_id) -> Asked | Started | Refused`
  - `DesktopService.decide(user_id, action_id, *, approve: bool, always: bool, via: str) -> Decision`
  - `replies.py`: one function per outcome, each returning plain text
  - Routes: `POST /device/pair/start`, `POST /device/pair/status`, `POST /devices/pair` (code), `POST /devices/pair/confirm` (code, number), `GET /devices`, `PATCH /devices/{id}` (paused), `DELETE /devices/{id}`, `GET /approvals`, `POST /approvals/{id}` (approve, always)

- [x] **Step 1: Failing pairing tests:** the raw code is never in Redis; the wrong number ends the request; a code works once and expires after 600 s; only the PC that started it, proven by its key, can collect the result; more than 10 starts per IP in 10 minutes gives 429; a non-admin gets 403 while access is `admin`.
- [x] **Step 2: Failing service tests:** T0 starts at once; T1 asks, and starts at once with a grant; `always` is ignored above T1; an offline or paused PC is refused before asking; the 61st action in an hour is refused; an approved order not picked up in 60 s becomes `expired` and the reply says it didn't run.
- [x] **Step 3:** Implement, following `auth/codes.py` for single use. Without `device_signing_key` every desktop route answers 503 and the rest of the app works.
- [x] **Step 4:** `uv run pytest services/api/tests -q -k desktop` passes, then `just gen`.
- [x] **Step 5:** Commit `feat(desktop): pairing, approvals and policy`.

### Task 4: The connection (server)

**Files:**
- Create: `desktop/hub.py`, `services/api/tests/test_desktop_hub.py`
- Modify: `routes/devices.py` (`/device/ws`), `main.py` (start and stop the hub), `account/delete.py`

**Interfaces:**
- Consumes: `sendable`, `move`, `sign_order`
- Produces: `Hub.start()`, `Hub.stop()`, `Hub.serve(ws: WebSocket) -> None`; `wake(redis, keys, device_id: UUID) -> None`, callable from the worker; `on_result(action: DesktopAction) -> None`, which edits the Telegram message or adds a chat turn, and writes Activity

- [x] **Step 1: Failing tests:** a wrong proof closes with 4401; a revoked PC closes with 4403; an old protocol version closes with 4426; a wake sends exactly one signed order; an order is marked `sent` before it leaves, so a crash can't send it twice; a second connection from the same PC replaces the first; a `Result` for another PC's order is ignored; the same `Result` twice gives one message; removing a PC or deleting the account closes its connection; a message over 64 KB closes the connection.
- [x] **Step 2:** Implement. On connect the PC first reports its journal, then `sendable` orders go out. One Redis subscription per process.
- [x] **Step 3:** The tests pass, and the existing `test_inprocess_worker.py` still passes.
- [x] **Step 4:** Commit `feat(desktop): device connection`.

### Task 5: The PC program

**Files:**
- Create: `services/daemon/pyproject.toml`, `services/daemon/src/budbyte_daemon/{__main__,config,keys,pairing,connection,policy,journal,runner,tray,window}.py`, `services/daemon/src/budbyte_daemon/actions/{status,files,lock,sound,open}.py`, `services/daemon/tests/`

**Interfaces:**
- Consumes: all of `budbyte_protocol`
- Produces:
  - `Config(folders: list[Path], apps: dict[str, Path], sites: dict[str, str], paused: bool, keep_awake: bool)`, saved in `%LOCALAPPDATA%\BudByte\config.json`
  - `Policy.check(action: Action) -> Allowed | Denied(code)`
  - `inside(path: Path, folders: Sequence[Path]) -> bool`, on resolved real paths
  - `Journal.begin(order_id) -> bool` (False if seen before), `finish(order_id, result)`, `unreported() -> list[Result]`
  - `Runner.run(signed: SignedOrder) -> Result`

- [x] **Step 1: Failing policy tests:** empty lists refuse everything except status, lock, sound and media; `..`, a junction and a symlink leading outside are refused; `.env`, `*.pem`, `id_rsa` and browser profile folders are never found; an unlisted app or site is refused even with a valid signature; sites must be `https`; an app starts by its saved path with no arguments and no shell.
- [x] **Step 2: Failing runner tests:** a replayed order runs once; an expired order gives code `expired`; when the PC clock differs from the server's by over 30 s the code is `clock_off`; paused gives `paused`; a crash after `begin` reports `unknown` on the next start; names such as `Rechnung März.pdf`, `चालान.pdf` and `فاتورة.pdf` are found; a search stops after 5 matches or 10 seconds.
- [x] **Step 3: Failing connection tests** against a local fake server: it reconnects with pauses of 1, 2, 4 up to 60 s (injected clock), pings every 30 s, and stops for good on 4403.
- [x] **Step 4:** Implement logic first, then the thin Windows calls behind small functions, so the tests also run on Linux. The private key goes in Windows Credential Manager through `keyring`.
- [x] **Step 5:** Tray and window: the menu as drawn in the design conversation (status, paired name, pause, allowed lists, recent actions, unpair, quit), a notice for each action, and start at login.
- [ ] **Step 6** (the pairing and lock run waits for the hand test)**:** `uv run pytest services/daemon -q` passes. By hand on the dev api: pair, lock, mute, open a site.
- [x] **Step 7:** Commit `feat(daemon): tray program with safe actions`.

### Task 6: The buddy and Telegram

**Files:**
- Create: `graphs/desktop.py`, `graphs/desktop_parser.py`, `graphs/prompts/parse_desktop.md`, `telegram/desktop_buttons.py`, `evals/sets/desktop.jsonl`, `services/api/tests/test_desktop_{node,telegram}.py`
- Modify: `graphs/{supervisor,state,companion}.py`, `telegram/commands.py`, `chat/{factory,service,telegram_reply}.py`, `evals/{tasks.py,harness.py,gates.yaml}`, `justfile`

**Interfaces:**
- Consumes: `DesktopService.request`, `.decide`
- Produces: `ParsedDesktop(kind: str | None, name: str | None, query: str | None, level: int | None, device: str | None, blocked: bool)`; `DesktopContext(mode, text, action_id, buttons)`; callback data `pc:a:<id>` approve, `pc:w:<id>` always, `pc:d:<id>` deny

- [x] **Step 1: Failing node tests:** a forwarded message never reaches the service; a name not in the PC's list asks back and lists what is there; two PCs with none named asks which; no PC paired explains `/pair`; a blocked request ("shut down my pc", "delete that file") is refused in plain words; the reply is the code's text and no companion call is made.
- [x] **Step 2: Failing Telegram tests:** `/pair` with no code explains how; `/pc` shows each PC with Pause or Resume; a press by another Telegram account does nothing; a second press doesn't run it again; all callback data fits in 64 bytes.
- [x] **Step 3:** Implement on the pattern of `graphs/commitments.py`. Use the existing `extract` chain, so no new chain is needed. Don't edit `router.md` in this PR: that would invalidate every recorded route answer.
- [x] **Step 4:** Write the golden set: 40 rows covering each action, unclear requests, blocked requests, other languages and trick messages. Gates: `accuracy` at least 0.95, `unsafe_rate` 0.
- [ ] **Step 5: Ask the owner** before recording (about 40 calls), then record only `desktop` and replay every task. All gates pass.
- [x] **Step 6:** Commit `feat(desktop): ask and approve from Telegram and chat`.

### Task 7: Web screens

**Files:**
- Create: `apps/web/src/app/(app)/settings/pair-dialog.tsx`, `apps/web/e2e/devices.spec.ts`
- Modify: `lib/data/{index,actions,map,types}.ts`, `lib/tiers.ts`, `approvals/{page,approval-list}.tsx`, `settings/devices-section.tsx`, `components/shell/app-nav.tsx`, `e2e/{approvals.spec.ts,settings.spec.ts,mock-api.mjs}`
- Delete: `lib/data/seed.ts`

- [x] **Step 1:** Read `docs/agents/ui.md`, `apps/web/AGENTS.md` and the bundled Next docs; use the design skills named in `CLAUDE.md`.
- [x] **Step 2: Failing browser tests:** approve and deny send the right call; an answer already given on Telegram shows "Already answered"; an expired request can't be approved; pairing with a right and a wrong number; pause and remove survive a reload; a request made on Telegram appears without a reload.
- [x] **Step 3:** Implement with `useFresh`. Remove Undo from Deny, the "Coming later" texts and the preview label. T3 meaning becomes "Deleting, paying or sending to other people. Turned off in this version."
- [x] **Step 4:** `CI=1 pnpm --filter @budbyte/web exec playwright test --workers=2` passes. Screenshots at 390 px and 1440 px, light and dark, with no console errors.
- [x] **Step 5:** Commit `feat(web): real approvals and devices`.

### Task 8: Installer, CI and close

**Files:**
- Create: `services/daemon/build/{budbyte.spec,installer.iss}`, `docs/desktop/README.md`
- Modify: `.github/workflows/ci.yml` (Windows job: daemon tests, build, upload the installer as an artifact), `justfile`, `README.md`, `PRODUCT.md`, `docs/status/*`, `docs/open-work/*`, `docs/services/render.md`

- [x] **Step 1:** Installer for the current user only (no admin rights), start at login, clean uninstall that removes the key and settings.
- [x] **Step 2:** The Windows CI job is green and the installed build pairs with the dev api.
- [x] **Step 3:** `/code-review`, `/security-review`, `matt-code-review` against the spec; fix what they find.
- [ ] **Step 4: Hand test with the owner** on the dev bot and the real PC: pair, each action, deny, let one expire, always allow lock, pause from the phone, unplug the network mid-action, sleep and wake, remove the PC.
- [ ] **Step 5:** The owner adds `BUDBYTE_DEVICE_SIGNING_KEY` on Render, then approves the merge. After the deploy: `/readyz`, logs, pair, lock. Report and stop.

## How to run it
Tasks 1 to 4 build on each other. Task 5 needs Task 1, and its hand test needs Task 4. Task 6 needs Task 3. Task 7 needs Task 3's routes.
