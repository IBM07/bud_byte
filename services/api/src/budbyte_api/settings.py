"""Typed runtime configuration. Everything comes from environment variables (12-factor)."""

from __future__ import annotations

from typing import Any, Literal, Self

from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "staging", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BUDBYTE_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    environment: Environment = "development"
    log_level: str = "INFO"
    service_name: str = "budbyte-api"

    database_url: SecretStr | None = None
    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")
    run_migrations_on_startup: bool = True
    # How long one idle BLPOP waits. Jobs are delivered instantly either way; this only sets
    # how often an idle worker re-asks (one billed command each on Upstash). Capped at 25 s so
    # a redeploy fits inside the host's ~30 s shutdown grace period.
    worker_block_seconds: float = Field(default=25.0, gt=0, le=25)
    # Run the worker loop inside the api process. For hosts without background workers
    # (Render free). Leave off where a separate `budbyte-worker` runs, or jobs are shared.
    inprocess_worker: bool = False

    telegram_bot_token: SecretStr | None = None
    telegram_webhook_secret: SecretStr | None = None
    telegram_path_secret: SecretStr | None = None

    # Prefix on EVERY Redis key (queues, dedupe, rate limits, quota, login codes). Dev and prod
    # share one Upstash database for now, so local runs must use a different prefix than prod.
    redis_key_prefix: str = Field(default="dev:", pattern=r"^[a-z0-9_-]+:$")

    # QStash signs its calls to /internal/tick with one of these (docs/services/upstash.md).
    # Unset: the endpoint answers 503 and only the worker's own ticker runs.
    qstash_current_signing_key: SecretStr | None = None
    qstash_next_signing_key: SecretStr | None = None

    # Signs every order to a PC (ADR 0011). Unset: the desktop routes answer 503. Changing it
    # means pairing every PC again.
    device_signing_key: SecretStr | None = None
    # Who may pair a PC: only the admin's account, or everybody.
    desktop_access: Literal["admin", "all"] = "admin"

    telegram_bot_username: str | None = None
    admin_telegram_id: int | None = None

    sentry_dsn: SecretStr | None = None
    web_origin: str = "http://localhost:3000"

    # --- Auth (Phase 2) ---
    session_secret: SecretStr | None = None
    session_ttl_days: int = Field(default=30, gt=0, le=365)
    login_code_ttl_seconds: int = Field(default=600, gt=0, le=3600)
    # Email magic links stay off until a sending domain exists (docs/services/email.md).
    email_login_enabled: bool = False
    brevo_api_key: SecretStr | None = None
    email_from: str | None = None

    # --- BYOK (Phase 2): Fernet key that encrypts users' own provider keys ---
    encryption_key: SecretStr | None = None

    # --- LLM providers (Phase 2). Only the gateway (budbyte_api.llm) reads these. ---
    groq_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    mistral_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None
    nvidia_nim_api_key: SecretStr | None = None
    cloudflare_account_id: str | None = None
    cloudflare_api_token: SecretStr | None = None
    # Embeddings for memory (ADR 0007). "fake" is an offline hash embedder for dev/tests only.
    embed_provider: Literal["cloudflare", "fake"] = "cloudflare"
    # Idle minutes after which the next message starts a new episode (the "Where was I?" unit).
    episode_gap_minutes: int = Field(default=120, ge=15, le=1440)
    llm_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    # Per-user daily credits on the shared (non-BYOK) budget. 1 credit ~ one LLM call.
    user_daily_credits: int = Field(default=150, ge=0)

    # --- Tracing (Langfuse). No keys -> tracing is a no-op. ---
    langfuse_public_key: SecretStr | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_host: str = "https://cloud.langfuse.com"

    @field_validator(
        "database_url",
        "redis_url",
        "telegram_bot_token",
        "telegram_webhook_secret",
        "telegram_path_secret",
        "sentry_dsn",
        "qstash_current_signing_key",
        "qstash_next_signing_key",
        "device_signing_key",
        "desktop_access",
        "telegram_bot_username",
        "admin_telegram_id",
        "session_secret",
        "brevo_api_key",
        "email_from",
        "encryption_key",
        "groq_api_key",
        "gemini_api_key",
        "mistral_api_key",
        "openrouter_api_key",
        "nvidia_nim_api_key",
        "cloudflare_account_id",
        "cloudflare_api_token",
        "langfuse_public_key",
        "langfuse_secret_key",
        mode="before",
    )
    @classmethod
    def _blank_means_unset(cls, value: Any, info: ValidationInfo) -> Any:
        """A blank `KEY=` line in .env means "not set", not "set to an empty string"."""
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        if isinstance(raw, str) and not raw.strip():
            return cls.model_fields[info.field_name or ""].default
        return value

    @model_validator(mode="after")
    def _require_secrets_outside_dev(self) -> Self:
        if self.environment in ("staging", "production"):
            missing = [
                name
                for name in (
                    "database_url",
                    "telegram_bot_token",
                    "telegram_webhook_secret",
                    "telegram_path_secret",
                    "telegram_bot_username",
                    "session_secret",
                    "encryption_key",
                )
                if getattr(self, name) is None
            ]
            if missing:
                raise ValueError(f"missing required settings for {self.environment}: {missing}")
        return self

    @model_validator(mode="after")
    def _prod_never_uses_the_dev_prefix(self) -> Self:
        if self.environment == "production" and self.redis_key_prefix == "dev:":
            raise ValueError("production must set BUDBYTE_REDIS_KEY_PREFIX (e.g. prod:)")
        return self

    @model_validator(mode="after")
    def _prod_never_uses_the_fake_embedder(self) -> Self:
        if self.environment == "production" and self.embed_provider == "fake":
            raise ValueError("embed_provider=fake is not allowed in production")
        return self

    @model_validator(mode="after")
    def _inprocess_worker_needs_a_token(self) -> Self:
        if self.inprocess_worker and self.telegram_bot_token is None:
            raise ValueError("inprocess_worker needs telegram_bot_token")
        return self

    @property
    def is_prod_like(self) -> bool:
        return self.environment in ("staging", "production")


def secret(value: SecretStr | None) -> str | None:
    return value.get_secret_value() if value is not None else None
