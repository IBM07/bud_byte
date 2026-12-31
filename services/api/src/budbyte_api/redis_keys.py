"""Every Redis key BudByte uses, behind one prefix.

Dev and prod share one Upstash database for now (docs/services/upstash.md), so every key is
namespaced by ``Settings.redis_key_prefix`` (``prod:`` in production, ``dev:`` locally, a random
prefix in tests). Never build a Redis key string anywhere else: add a method here.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RedisKeys:
    prefix: str

    def _k(self, *parts: str | int) -> str:
        return self.prefix + ":".join(str(p) for p in parts)

    # --- queue (budbyte_api.queue / worker) ---
    def queue(self, lane: str) -> str:
        return self._k("queue", lane)

    def queue_wake(self) -> str:
        """LIST of wake tokens, one per pushed job: idle workers block on it, not on the lanes."""
        return self._k("queue", "wake")

    def processing(self, worker_id: str) -> str:
        return self._k("processing", worker_id)

    def workers(self) -> str:
        """ZSET of worker_id -> last heartbeat (unix seconds); the reaper reads it."""
        return self._k("workers")

    # --- nudges (ADR 0009) ---
    def nudge_due(self) -> str:
        """ZSET of nudges and check-ins -> due time (unix seconds). Rebuildable from Postgres."""
        return self._k("nudge", "due")

    def nudge_sent(self, kind: str, ident: str, due: int) -> str:
        """The text of a nudge or check-in already delivered, so a retried job never repeats it."""
        return self._k("nudge", "sent", kind, ident, due)

    def nudge_count(self, user_id: str, day: str) -> str:
        """Nudges sent on the user's local ``day``; checked against their daily maximum."""
        return self._k("nudge", "count", user_id, day)

    def todo_message(self, chat_id: int, message_id: int) -> str:
        """The latest text and buttons of an edited nudge, for a second press on it."""
        return self._k("nudge", "message", chat_id, message_id)

    # --- telegram webhook ---
    def tg_update(self, update_id: int) -> str:
        return self._k("tg", "update", update_id)

    def tg_reply(self, reply_id: str) -> str:
        """Where a sent reply is on Telegram, so a to-do found later can be added to it."""
        return self._k("tg", "reply", reply_id)

    def tg_turn_reply(self, update_id: int) -> str:
        """The finished reply and how much of it was sent, kept until delivery succeeds."""
        return self._k("tg", "reply", update_id)

    def tg_chat_rate(self, chat_id: int) -> str:
        return self._k("rl", "tg", "chat", chat_id)

    # --- auth ---
    def login_code(self, code_hash: str) -> str:
        return self._k("auth", "login", code_hash)

    def auth_rate(self, scope: str, ident: str) -> str:
        return self._k("rl", "auth", scope, ident)

    # --- desktop (ADR 0011) ---
    def pair_code(self, code_hash: str) -> str:
        return self._k("desktop", "pair", code_hash)

    def device_online(self, device_id: str) -> str:
        """Exists while the PC is connected; refreshed every few minutes."""
        return self._k("desktop", "online", device_id)

    def device_wake(self) -> str:
        """CHANNEL of device ids with something new in Postgres, for whoever holds their line."""
        return self._k("desktop", "wake")

    def desktop_told(self, action_id: str, status: str) -> str:
        """The user was messaged about this outcome, so a retried job never repeats it."""
        return self._k("desktop", "told", action_id, status)

    # --- llm gateway / quota ---
    def cooldown(self, provider: str, model: str) -> str:
        return self._k("llm", "cooldown", provider, model)

    def model_usage(self, day: str, provider: str, model: str) -> str:
        return self._k("llm", "usage", day, provider, model)

    def user_credits(self, day: str, user_id: str) -> str:
        return self._k("llm", "credits", day, user_id)

    def llm_cache(self, digest: str) -> str:
        return self._k("llm", "cache", digest)

    def embed_calls(self, day: str) -> str:
        """Provider calls made today (UTC) by ``Gateway.embed``; checked against the daily limit."""
        return self._k("llm", "embed_calls", day)

    def embed_user_calls(self, day: str, user_id: str) -> str:
        """One user's embed provider calls today (UTC); checked against the per-user cap."""
        return self._k("llm", "embed_user_calls", day, user_id)

    def rerank_calls(self, day: str) -> str:
        """Provider calls today (UTC) by ``Gateway.rerank``; checked against the daily limit."""
        return self._k("llm", "rerank_calls", day)

    def rerank_user_calls(self, day: str, user_id: str) -> str:
        """One user's rerank provider calls today (UTC); checked against the per-user cap."""
        return self._k("llm", "rerank_user_calls", day, user_id)

    # --- memory ---
    def profile_propose_lock(self, user_id: str) -> str:
        """One profile-proposal job at a time per user."""
        return self._k("memory", "profile_propose_lock", user_id)

    def episode_summary_failed(self, user_id: str, episode_id: str, last_message_id: str) -> str:
        """Set for 10 minutes after an inline episode summary failed for this exact state."""
        return self._k("memory", "episode_summary_failed", user_id, episode_id, last_message_id)

    # --- account (ADR 0010) ---
    def account_deleted(self, user_id: str) -> str:
        """Set when an account was deleted: jobs and turns still waiting for it do nothing."""
        return self._k("account", "deleted", user_id)

    def account_delete_asked(self, tg_id: int) -> str:
        """/deleteaccount was sent: for 5 minutes the typed phrase deletes the account."""
        return self._k("account", "delete_asked", tg_id)

    # --- chat ---
    def turn_lock(self, user_id: str) -> str:
        """Per-user lock: one agent turn at a time per conversation thread (spec D5)."""
        return self._k("chat", "turn_lock", user_id)

    def tg_turn_done(self, update_id: int) -> str:
        """Set once the Telegram reply for this update was sent (at-least-once dedupe)."""
        return self._k("tg", "turn_done", update_id)
