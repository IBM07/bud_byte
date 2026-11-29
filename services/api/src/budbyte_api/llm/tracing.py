"""Gateway tracing. Langfuse when both keys are set, otherwise a no-op.

Tracing must NEVER break an LLM call: every tracer swallows its own errors. Message bodies go to
Langfuse only (spec D7: never to our logs).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

import structlog

from budbyte_api.llm.types import Attempt, ChatMessage, Task, Tier, Usage
from budbyte_api.settings import Settings

log = structlog.get_logger()


@dataclass(frozen=True, slots=True)
class GenerationTrace:
    """One gateway call (all attempts included)."""

    task: Task
    name: str
    ok: bool
    provider: str | None
    model: str | None
    tier: Tier
    usage: Usage
    latency_ms: int
    attempts: list[Attempt] = field(default_factory=lambda: [])
    messages: list[ChatMessage] = field(default_factory=lambda: [])
    output: str | None = None
    user_id: str | None = None
    byok: bool = False


class Tracer(Protocol):
    def record(self, trace: GenerationTrace) -> None: ...

    def flush(self) -> None: ...


class NoopTracer:
    def record(self, trace: GenerationTrace) -> None:
        return None

    def flush(self) -> None:
        return None


class LangfuseTracer:
    def __init__(self, client: Any) -> None:
        self._client = client

    def record(self, trace: GenerationTrace) -> None:
        try:
            generation = self._client.start_observation(
                name=trace.name,
                as_type="generation",
                model=trace.model,
                input=trace.messages,
                output=trace.output,
                level="DEFAULT" if trace.ok else "ERROR",
                status_message=None if trace.ok else "all providers failed",
                usage_details={
                    "input": trace.usage.prompt_tokens,
                    "output": trace.usage.completion_tokens,
                },
                metadata={
                    "task": trace.task,
                    "provider": trace.provider,
                    "tier": trace.tier,
                    "latency_ms": trace.latency_ms,
                    "byok": trace.byok,
                    "user_id": trace.user_id,
                    "attempts": [
                        {"provider": a.provider, "model": a.model, "reason": a.reason}
                        for a in trace.attempts
                    ],
                },
            )
            generation.end()
        except Exception:
            log.warning("llm_trace_failed")

    def flush(self) -> None:
        try:
            self._client.flush()
        except Exception:
            log.warning("llm_trace_flush_failed")


def build_tracer(settings: Settings) -> Tracer:
    public, secret = settings.langfuse_public_key, settings.langfuse_secret_key
    if public is None or secret is None:
        return NoopTracer()
    try:
        from langfuse import Langfuse

        client = Langfuse(
            public_key=public.get_secret_value(),
            secret_key=secret.get_secret_value(),
            host=settings.langfuse_host,
        )
    except Exception:
        log.warning("langfuse_init_failed")
        return NoopTracer()
    return LangfuseTracer(client)
