from __future__ import annotations

from copy import deepcopy
from importlib import resources
from typing import Any

import pytest
import yaml
from pydantic import SecretStr, ValidationError

from budbyte_api.llm.chains import ChainConfig, Step, load_chains
from budbyte_api.llm.providers import ProviderSpec, ThinkFilter, strip_think
from budbyte_api.llm.tracing import (
    GenerationTrace,
    LangfuseTracer,
    NoopTracer,
    build_tracer,
)
from budbyte_api.llm.types import Attempt, Usage
from budbyte_api.settings import Settings


def test_step_splits_on_first_slash() -> None:
    step = Step.parse("groq/openai/gpt-oss-120b")
    assert (step.provider, step.model) == ("groq", "openai/gpt-oss-120b")
    with pytest.raises(ValueError, match="provider/model"):
        Step.parse("nomodel")


def test_packaged_chains_load_and_every_step_provider_exists() -> None:
    cfg = load_chains()
    assert set(cfg.chains) == {"route", "extract", "agent", "judge"}
    for task_chains in cfg.chains.values():
        for steps in (task_chains.full, task_chains.small or []):
            for step in steps:
                assert step.provider in cfg.providers
                assert step.id in cfg.daily_limits


def test_verified_model_ids_and_judge_family() -> None:
    cfg = load_chains()
    agent = cfg.chain("agent", "full")
    assert agent[0].id == "groq/openai/gpt-oss-120b"
    assert "groq/qwen/qwen3.8-27b" in [s.id for s in agent]
    assert cfg.chain("route", "full")[0].id == "groq/openai/gpt-oss-20b"
    assert "gemini/gemini-3.5-flash" in [s.id for s in agent]
    judge_family = cfg.providers[cfg.chain("judge", "full")[0].provider].family
    assert judge_family != cfg.providers[agent[0].provider].family
    assert cfg.chain("judge", "small") == cfg.chain("judge", "full")  # no small: reuse full


def test_chains_yaml_ships_in_the_package() -> None:
    resource = resources.files("budbyte_api.llm").joinpath("chains.yaml")
    assert resource.is_file()
    assert "providers:" in resource.read_text("utf-8")


def _raw() -> dict[str, Any]:
    text = resources.files("budbyte_api.llm").joinpath("chains.yaml").read_text("utf-8")
    return yaml.safe_load(text)


def test_unverified_ids_are_marked_in_yaml() -> None:
    text = resources.files("budbyte_api.llm").joinpath("chains.yaml").read_text("utf-8")
    for line in text.splitlines():
        if line.strip().startswith('- "') and "mistral/" in line:
            assert "# unverified" in line


def test_unknown_provider_is_rejected() -> None:
    raw = deepcopy(_raw())
    raw["chains"]["route"]["full"].append("ghost/model")
    with pytest.raises(ValidationError, match="unknown provider"):
        ChainConfig.model_validate(raw)


def test_missing_daily_limit_is_rejected() -> None:
    raw = deepcopy(_raw())
    del raw["daily_limits"]["groq/openai/gpt-oss-20b"]
    with pytest.raises(ValidationError, match="daily_limits"):
        ChainConfig.model_validate(raw)


def test_judge_must_differ_in_family_from_agent() -> None:
    raw = deepcopy(_raw())
    raw["chains"]["judge"]["full"] = ["groq/openai/gpt-oss-20b"]
    with pytest.raises(ValidationError, match="different model family"):
        ChainConfig.model_validate(raw)


def test_load_chains_from_explicit_path(tmp_path: Any) -> None:
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump(_raw()), "utf-8")  # pyright: ignore[reportUnknownMemberType]
    assert load_chains(path).chain("agent", "full")[0].provider == "groq"


def test_base_url_templating_and_missing_account() -> None:
    spec = ProviderSpec(
        base_url="https://x/{cloudflare_account_id}/v1/", key="cloudflare_api_token", family="m"
    )
    base: dict[str, Any] = {"environment": "test", "database_url": None, "sentry_dsn": None}
    assert spec.resolve_base_url(Settings(**base)) is None
    assert spec.resolve_base_url(Settings(**base, cloudflare_account_id="a1")) == "https://x/a1/v1"


def test_strip_think() -> None:
    assert strip_think("<think>a\nb</think>  hi") == "hi"
    assert strip_think("hi <think>never closed") == "hi"
    assert strip_think("plain") == "plain"


def test_think_filter_split_tags_and_lookalike_prefix() -> None:
    f = ThinkFilter()
    out = [f.feed(c) for c in ["a <", "b ", "<thi", "nk>x</thi", "nk> c"]]
    out.append(f.flush())
    assert "".join(out) == "a <b c"


def test_build_tracer_is_noop_without_both_keys() -> None:
    base: dict[str, Any] = {"environment": "test", "database_url": None, "sentry_dsn": None}
    assert isinstance(build_tracer(Settings(**base)), NoopTracer)
    only_public = Settings(**base, langfuse_public_key=SecretStr("pk"))
    assert isinstance(build_tracer(only_public), NoopTracer)


class _FakeObservation:
    def __init__(self) -> None:
        self.ended = False

    def end(self) -> None:
        self.ended = True


class _FakeLangfuse:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}
        self.obs = _FakeObservation()

    def start_observation(self, **kwargs: Any) -> _FakeObservation:
        self.kwargs = kwargs
        return self.obs

    def flush(self) -> None:
        raise RuntimeError("flush failed")


def _trace() -> GenerationTrace:
    return GenerationTrace(
        task="agent",
        name="llm.agent",
        ok=True,
        provider="groq",
        model="m",
        tier="full",
        usage=Usage(1, 2),
        latency_ms=5,
        attempts=[Attempt("gemini", "g", "429")],
        output="text",
    )


def test_langfuse_tracer_records_generation_and_swallows_errors() -> None:
    client = _FakeLangfuse()
    tracer = LangfuseTracer(client)
    tracer.record(_trace())
    assert client.kwargs["as_type"] == "generation"
    assert client.kwargs["model"] == "m"
    assert client.kwargs["usage_details"] == {"input": 1, "output": 2}
    assert client.kwargs["metadata"]["provider"] == "groq"
    assert client.kwargs["metadata"]["attempts"] == [
        {"provider": "gemini", "model": "g", "reason": "429"}
    ]
    assert client.obs.ended
    tracer.flush()  # raises inside the client, must not propagate

    class Broken:
        def start_observation(self, **_: Any) -> None:
            raise RuntimeError("boom")

    LangfuseTracer(Broken()).record(_trace())


def test_packaged_embeddings_block() -> None:
    emb = load_chains().embeddings
    assert emb.model.id == "cloudflare/@cf/baai/bge-small-en-v1.5"
    assert (emb.dims, emb.max_batch, emb.daily_limit) == (384, 50, 5000)
    assert emb.per_user_daily_limit == 500


def test_missing_embeddings_block_is_rejected() -> None:
    raw = deepcopy(_raw())
    del raw["embeddings"]
    with pytest.raises(ValidationError, match="embeddings"):
        ChainConfig.model_validate(raw)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("model", "no-slash"),
        ("dims", 0),
        ("max_batch", 0),
        ("daily_limit", -1),
        ("per_user_daily_limit", 0),
        ("extra", 1),
    ],
)
def test_invalid_embeddings_block_is_rejected(field: str, value: Any) -> None:
    raw = deepcopy(_raw())
    raw["embeddings"][field] = value
    with pytest.raises(ValidationError):
        ChainConfig.model_validate(raw)


def test_embeddings_provider_must_exist() -> None:
    raw = deepcopy(_raw())
    raw["embeddings"]["model"] = "ghost/some-model"
    with pytest.raises(ValidationError, match="embeddings"):
        ChainConfig.model_validate(raw)


def test_packaged_rerank_block() -> None:
    rr = load_chains().rerank
    assert rr.model.id == "cloudflare/@cf/baai/bge-reranker-base"
    assert (rr.max_contexts, rr.daily_limit, rr.per_user_daily_limit) == (10, 5000, 500)


def test_missing_rerank_block_is_rejected() -> None:
    raw = deepcopy(_raw())
    del raw["rerank"]
    with pytest.raises(ValidationError, match="rerank"):
        ChainConfig.model_validate(raw)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("model", "no-slash"),
        ("max_contexts", 0),
        ("daily_limit", 0),
        ("per_user_daily_limit", -1),
        ("extra", 1),
    ],
)
def test_invalid_rerank_block_is_rejected(field: str, value: Any) -> None:
    raw = deepcopy(_raw())
    raw["rerank"][field] = value
    with pytest.raises(ValidationError):
        ChainConfig.model_validate(raw)


def test_rerank_provider_must_exist() -> None:
    raw = deepcopy(_raw())
    raw["rerank"]["model"] = "ghost/some-model"
    with pytest.raises(ValidationError, match="rerank"):
        ChainConfig.model_validate(raw)


@pytest.mark.parametrize("block", ["embeddings", "rerank"])
def test_embed_and_rerank_run_on_cloudflare_only(block: str) -> None:
    """The client for both speaks Cloudflare's own API, whatever the config names."""
    raw = deepcopy(_raw())
    raw[block]["model"] = "groq/some-model"
    with pytest.raises(ValidationError, match=f"{block}.*cloudflare"):
        ChainConfig.model_validate(raw)
