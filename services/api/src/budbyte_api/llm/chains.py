"""chains.yaml loader. Validated with pydantic; a bad file fails at startup, not mid-request."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from budbyte_api.llm.providers import ProviderSpec
from budbyte_api.llm.types import Task

ChainTier = Literal["full", "small"]


@dataclass(frozen=True, slots=True)
class Step:
    provider: str
    model: str

    @property
    def id(self) -> str:
        return f"{self.provider}/{self.model}"

    @classmethod
    def parse(cls, raw: str) -> Step:
        provider, sep, model = raw.partition("/")  # split on the FIRST "/"
        if not sep or not provider or not model:
            raise ValueError(f"chain step {raw!r} must look like 'provider/model'")
        return cls(provider=provider, model=model)


class TaskChains(BaseModel):
    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    full: list[Step]
    small: list[Step] | None = None

    @field_validator("full", "small", mode="before")
    @classmethod
    def _parse_steps(cls, value: Any) -> Any:
        if value is None:
            return None
        if not isinstance(value, list):
            raise ValueError("a chain must be a list of 'provider/model' strings")
        steps: list[Any] = value  # pyright: ignore[reportUnknownVariableType]
        return [Step.parse(s) if isinstance(s, str) else s for s in steps]

    @field_validator("full")
    @classmethod
    def _full_not_empty(cls, value: list[Step]) -> list[Step]:
        if not value:
            raise ValueError("the full chain must have at least one step")
        return value


class EmbedConfig(BaseModel):
    """The ``embeddings:`` block: one model, no chain (vectors from two models can't be mixed)."""

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    model: Step
    dims: int = Field(gt=0)
    max_batch: int = Field(gt=0)
    daily_limit: int = Field(gt=0)  # provider calls per UTC day
    per_user_daily_limit: int = Field(gt=0)  # provider calls per user per UTC day

    @field_validator("model", mode="before")
    @classmethod
    def _parse_model(cls, value: Any) -> Any:
        return Step.parse(value) if isinstance(value, str) else value


class RerankConfig(BaseModel):
    """The ``rerank:`` block (ADR 0008): one cross-encoder that gates ambient recall."""

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    model: Step
    max_contexts: int = Field(gt=0)  # candidates scored in one call
    daily_limit: int = Field(gt=0)  # provider calls per UTC day
    per_user_daily_limit: int = Field(gt=0)  # provider calls per user per UTC day

    @field_validator("model", mode="before")
    @classmethod
    def _parse_model(cls, value: Any) -> Any:
        return Step.parse(value) if isinstance(value, str) else value


class ChainConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    providers: dict[str, ProviderSpec]
    chains: dict[Task, TaskChains]
    daily_limits: dict[str, int]
    embeddings: EmbedConfig
    rerank: RerankConfig

    @model_validator(mode="after")
    def _validate(self) -> Self:
        for task, task_chains in self.chains.items():
            for tier in ("full", "small"):
                steps: list[Step] = getattr(task_chains, tier) or []
                for step in steps:
                    if step.provider not in self.providers:
                        raise ValueError(f"{task}/{tier}: unknown provider in {step.id!r}")
                    if step.id not in self.daily_limits:
                        raise ValueError(f"{task}/{tier}: no daily_limits entry for {step.id!r}")
        for name, model in (("embeddings", self.embeddings.model), ("rerank", self.rerank.model)):
            if model.provider not in self.providers:
                raise ValueError(f"{name}: unknown provider in {model.id!r}")
            if model.provider != "cloudflare":  # the only API their clients speak
                raise ValueError(f"{name}: the provider must be cloudflare, not {model.id!r}")
        for task in ("route", "extract", "agent", "judge"):
            if task not in self.chains:
                raise ValueError(f"missing chain for task {task!r}")
        agent_family = self.providers[self.chains["agent"].full[0].provider].family
        judge_family = self.providers[self.chains["judge"].full[0].provider].family
        if agent_family == judge_family:
            raise ValueError("judge must use a different model family than the agent's first step")
        return self

    def first_model(self, provider: str) -> str | None:
        """The first model any chain uses on ``provider`` (cheap tasks are looked at first)."""
        for task in ("route", "extract", "agent", "judge"):
            for step in self.chains[task].full:
                if step.provider == provider:
                    return step.model
        return None

    def chain(self, task: Task, tier: ChainTier) -> list[Step]:
        task_chains = self.chains[task]
        if tier == "small" and task_chains.small:
            return list(task_chains.small)
        return list(task_chains.full)


def load_chains(path: Path | None = None) -> ChainConfig:
    """Load chains.yaml (the packaged copy when ``path`` is None)."""
    if path is None:
        text = resources.files("budbyte_api.llm").joinpath("chains.yaml").read_text("utf-8")
    else:
        text = path.read_text("utf-8")
    return ChainConfig.model_validate(yaml.safe_load(text))
