"""Factory hook for record mode; tickets 07/11 wire the real gateway."""

from __future__ import annotations

from budbyte_api.llm.types import LLMGateway


def build_live_gateway() -> LLMGateway:
    raise RuntimeError(
        "live gateway not available until ticket 07's llm.factory exists; "
        "wire it in evals/live.py build_live_gateway()"
    )
