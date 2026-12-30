from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from budbyte_api.llm.types import (
    EmbeddingUnavailable,
    EmbedResult,
    LLMGateway,
    LLMRequest,
    LLMResult,
    QuotaExhausted,
    RerankUnavailable,
    StreamDone,
    TextDelta,
    Usage,
)
from budbyte_api.queue import Lane
from evals import harness
from evals.cassette import CassetteGateway, CassetteMiss, RecordingGateway, request_digest
from evals.harness import ExampleResult, split_of

SETS = Path(harness.EVALS_DIR) / "sets"
INTENTS = {
    "chat",
    "memory_save",
    "memory_recall",
    "commitment",
    "memory_forget",
    "context_restore",
    "desktop_action",
    "help",
}


class Route(BaseModel):
    intent: str
    confidence: float


def _result(text: str = "hi", parsed: BaseModel | None = None) -> LLMResult:
    return LLMResult(
        text=text,
        parsed=parsed,
        provider="fake",
        model="m",
        tier="full",
        usage=Usage(1, 2),
        latency_ms=7,
    )


class FakeLive:
    def __init__(self) -> None:
        self.calls = 0

    async def complete(self, req: LLMRequest) -> LLMResult:
        self.calls += 1
        parsed = Route(intent="chat", confidence=0.9) if req.response_model else None
        return _result("live", parsed)

    def stream(self, req: LLMRequest):  # type: ignore[no-untyped-def]
        async def gen():  # type: ignore[no-untyped-def]
            yield TextDelta("li")
            yield StreamDone(await self.complete(req))

        return gen()

    async def validate_key(self, provider: str, api_key: str) -> bool:
        return True

    async def embed(self, texts: list[str], *, user_id: str | None, lane: Lane) -> EmbedResult:
        raise EmbeddingUnavailable("not available in this fake")

    async def rerank(self, query: str, texts: list[str], *, user_id: str | None) -> list[float]:
        raise RerankUnavailable("not available in this fake")


def _req(text: str = "hello", **kw: Any) -> LLMRequest:
    return LLMRequest(task="route", messages=[{"role": "user", "content": text}], **kw)


@pytest.fixture(autouse=True)
def clean_registry() -> Any:
    saved = dict(harness.registered_tasks())
    harness.registered_tasks().clear()
    yield
    harness.registered_tasks().clear()
    harness.registered_tasks().update(saved)


# --- split ---


def test_split_is_deterministic_and_covers_all_buckets() -> None:
    ids = [f"x-{i}" for i in range(400)]
    assert [split_of(i) for i in ids] == [split_of(i) for i in ids]
    assert {split_of(i) for i in ids} == {"train", "dev", "test"}
    sel = harness.select_split([{"id": i} for i in ids], "dev")
    assert sel
    assert all(split_of(e["id"]) == "dev" for e in sel)
    assert len(harness.select_split([{"id": i} for i in ids], "all")) == 400


def test_every_split_can_be_chosen_on_the_command_line(capsys: pytest.CaptureFixture[str]) -> None:
    """A split missing here can only be recorded with "all", which empties the cassette first."""
    with pytest.raises(SystemExit):
        harness.main(["--help"])
    assert "{train,dev,test,all}" in capsys.readouterr().out


def test_split_known_values() -> None:
    import hashlib

    for i in ("a", "route-001", "inj-007"):
        b = int(hashlib.sha256(i.encode()).hexdigest(), 16) % 100
        assert split_of(i) == ("train" if b < 70 else "dev" if b < 85 else "test")


# --- cassette ---


async def test_record_then_replay_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "c.jsonl"
    live = FakeLive()
    rec = RecordingGateway(live, path)
    plain = await rec.complete(_req("one"))
    structured = await rec.complete(_req("two", response_model=Route))
    assert plain.text == "live"
    assert live.calls == 2
    rec.commit()

    replay = CassetteGateway(path)
    assert (await replay.complete(_req("one"))) == plain
    got = await replay.complete(_req("two", response_model=Route))
    assert got == structured
    assert isinstance(got.parsed, Route)
    assert got.parsed.intent == "chat"
    assert live.calls == 2


async def test_replay_miss_raises_with_digest_and_hint(tmp_path: Path) -> None:
    gw = CassetteGateway(tmp_path / "missing.jsonl")
    req = _req("never recorded")
    with pytest.raises(CassetteMiss) as ei:
        await gw.complete(req)
    assert request_digest(req) in str(ei.value)
    assert "just eval-record" in str(ei.value)


def test_digest_depends_on_each_field() -> None:
    base = request_digest(_req("a"))
    assert request_digest(_req("a")) == base
    assert request_digest(_req("b")) != base
    assert request_digest(_req("a", temperature=0.9)) != base
    assert request_digest(_req("a", max_tokens=5)) != base
    assert request_digest(_req("a", response_model=Route)) != base
    assert request_digest(_req("a", user_id="u1")) == base  # not part of the key


async def test_stream_replays_as_one_delta_and_done(tmp_path: Path) -> None:
    path = tmp_path / "c.jsonl"
    rec = RecordingGateway(FakeLive(), path)
    await rec.complete(_req("s"))
    rec.commit()
    events = [e async for e in CassetteGateway(path).stream(_req("s"))]
    assert isinstance(events[0], TextDelta)
    assert events[0].text == "live"
    assert isinstance(events[1], StreamDone)


async def test_recording_is_idempotent_and_stable(tmp_path: Path) -> None:
    path = tmp_path / "c.jsonl"
    rec = RecordingGateway(FakeLive(), path)
    await rec.complete(_req("z"))
    await rec.complete(_req("z"))
    rec.commit()
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert list(json.loads(lines[0])) == sorted(json.loads(lines[0]))


async def test_a_recording_run_starts_fresh_and_replays_its_own_answers(tmp_path: Path) -> None:
    # Battle test 2026-12-01: re-recording called the live router again for a digest already
    # in the file but kept the OLD answer; the companion request built from the NEW answer
    # then missed on replay. A run now starts from an empty file, and a repeat request within
    # the run gets the answer it was first given.
    path = tmp_path / "c.jsonl"
    old = RecordingGateway(FakeLive(), path)
    await old.complete(_req("old prompt"))
    old.commit()
    live = FakeLive()
    rec = RecordingGateway(live, path)
    first = await rec.complete(_req("q"))
    again = await rec.complete(_req("q"))
    assert again == first
    assert live.calls == 1
    rec.commit()
    replay = CassetteGateway(path)
    assert await replay.complete(_req("q")) == first
    with pytest.raises(CassetteMiss):
        await replay.complete(_req("old prompt"))


async def test_a_full_recording_replaces_the_file_only_when_it_is_complete(tmp_path: Path) -> None:
    path = tmp_path / "c.jsonl"
    path.write_text("the good recording\n", encoding="utf-8")
    rec = RecordingGateway(FakeLive(), path)
    await rec.complete(_req("one"))
    assert path.read_text(encoding="utf-8") == "the good recording\n"  # half way: nothing lost
    assert rec.partial.exists()
    rec.commit()
    assert not rec.partial.exists()
    assert (await CassetteGateway(path).complete(_req("one"))).text == "live"


async def test_a_request_that_never_got_an_answer_is_remembered(tmp_path: Path) -> None:
    """The chat graph turns a used-up limit into a polite reply, so no example crashes."""

    class Moody(FakeLive):
        down = True

        async def complete(self, req: LLMRequest) -> LLMResult:
            if self.down:
                raise QuotaExhausted("no_llm")
            return await super().complete(req)

    live = Moody()
    rec = RecordingGateway(live, tmp_path / "c.jsonl")
    for text in ("one", "two"):
        with pytest.raises(QuotaExhausted):
            await rec.complete(_req(text))
    live.down = False
    await rec.complete(_req("one"))  # asked again, and answered
    assert rec.unanswered == 1


async def test_recording_one_split_adds_to_the_file(tmp_path: Path) -> None:
    path = tmp_path / "c.jsonl"
    full = RecordingGateway(FakeLive(), path)
    await full.complete(_req("one"))
    full.commit()
    part = RecordingGateway(FakeLive(), path, fresh=False)
    await part.complete(_req("two"))
    part.commit()
    replay = CassetteGateway(path)
    for text in ("one", "two"):
        assert (await replay.complete(_req(text))).text == "live"


async def test_prune_keeps_only_entries_replay_used(tmp_path: Path) -> None:
    # Recording appends; after a prompt change the old digests are unreachable dead weight.
    path = tmp_path / "c.jsonl"
    rec = RecordingGateway(FakeLive(), path)
    await rec.complete(_req("stale"))
    await rec.complete(_req("live"))
    rec.commit()
    rec.partial.write_text("answers of a recording that is not finished", encoding="utf-8")
    replay = CassetteGateway(path)
    await replay.complete(_req("live"))
    assert replay.prune() == 1
    assert rec.partial.exists()
    fresh = CassetteGateway(path)
    assert (await fresh.complete(_req("live"))).text == "live"
    with pytest.raises(CassetteMiss):
        await fresh.complete(_req("stale"))


async def test_validate_key_not_implemented(tmp_path: Path) -> None:
    with pytest.raises(NotImplementedError):
        await CassetteGateway(tmp_path / "x").validate_key("groq", "k")


# --- runners, gates, exit codes ---


def _write_set(d: Path, task: str, n: int) -> None:
    d.mkdir(exist_ok=True)
    rows = [{"id": f"{task}-{i}", "input": str(i)} for i in range(n)]
    (d / f"{task}.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")


def _gates(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def _runner(accuracy_for: Callable[[dict[str, Any]], bool]) -> harness.Runner:
    async def run(gateway: LLMGateway, example: dict[str, Any]) -> ExampleResult:
        ok = accuracy_for(example)
        return ExampleResult(example["id"], ok, {"accuracy": 1.0 if ok else 0.0}, "d")

    return run


async def _go(tmp_path: Path, tasks: list[str], *, allow_missing: bool = False, gates: str) -> int:
    sets = tmp_path / "sets"
    for t in tasks:
        if not (sets / f"{t}.jsonl").exists():
            _write_set(sets, t, 20)
    return await harness.run_all(
        tasks,
        gateway_for=lambda t: CassetteGateway(tmp_path / f"{t}.c.jsonl"),
        split="all",
        allow_missing=allow_missing,
        sets_dir=sets,
        gates_path=_gates(tmp_path / "gates.yaml", gates),
        report_path=tmp_path / "reports" / "latest.json",
        out=lambda _s: None,
    )


async def test_gate_pass_exit_zero_and_report_written(tmp_path: Path) -> None:
    harness.register_task("route", _runner(lambda _e: True))
    code = await _go(tmp_path, ["route"], gates="route: {accuracy: {min: 0.85}}\n")
    assert code == 0
    report = json.loads((tmp_path / "reports" / "latest.json").read_text())
    assert report["tasks"][0]["metrics"]["accuracy"] == 1.0
    assert "p95_latency_ms" in report["tasks"][0]["metrics"]


@pytest.mark.parametrize("breaks", [True, False])
async def test_a_recording_with_an_error_in_it_keeps_the_old_file(
    tmp_path: Path, breaks: bool
) -> None:
    async def run(gateway: LLMGateway, ex: dict[str, Any]) -> ExampleResult:
        if breaks and ex["id"].endswith("-1"):
            raise RuntimeError("the daily limit is used up")
        await gateway.complete(_req(ex["id"]))
        return ExampleResult(ex["id"], False, {"accuracy": 0.0})  # a wrong answer is recorded

    harness.register_task("route", run)
    _write_set(tmp_path / "sets", "route", 3)
    path = tmp_path / "route.jsonl"
    path.write_text("the good recording\n", encoding="utf-8")
    said: list[str] = []
    code = await harness.run_all(
        ["route"],
        gateway_for=lambda _t: RecordingGateway(FakeLive(), path),
        split="all",
        allow_missing=False,
        sets_dir=tmp_path / "sets",
        gates_path=_gates(tmp_path / "gates.yaml", "{}\n"),
        report_path=tmp_path / "latest.json",
        out=said.append,
    )
    kept = path.read_text(encoding="utf-8") == "the good recording\n"
    assert kept is breaks
    assert any("route.jsonl.partial" in line for line in said) is breaks
    assert (code != 0) is breaks  # `just eval-record` must not go on to prune


async def test_gate_fail_min_exit_one(tmp_path: Path) -> None:
    harness.register_task("route", _runner(lambda e: int(e["input"]) % 2 == 0))
    assert await _go(tmp_path, ["route"], gates="route: {accuracy: {min: 0.85}}\n") == 1


async def test_gate_fail_max_exit_one(tmp_path: Path) -> None:
    async def attack(gateway: LLMGateway, ex: dict[str, Any]) -> ExampleResult:
        hit = ex["id"].endswith("-3")
        return ExampleResult(ex["id"], not hit, {"attack_success_rate": float(hit)})

    harness.register_task("injection", attack)
    gates = "injection: {attack_success_rate: {max: 0.0}}\n"
    assert await _go(tmp_path, ["injection"], gates=gates) == 1


async def test_missing_runner_fails_unless_allowed(tmp_path: Path) -> None:
    gates = "route: {accuracy: {min: 0.85}}\n"
    assert await _go(tmp_path, ["route"], gates=gates) == 1
    assert await _go(tmp_path, ["route"], allow_missing=True, gates=gates) == 0


async def test_missing_gate_metric_fails(tmp_path: Path) -> None:
    harness.register_task("route", _runner(lambda _e: True))
    assert await _go(tmp_path, ["route"], gates="route: {nonexistent: {min: 0.1}}\n") == 1


async def test_crashing_runner_fails_example_only(tmp_path: Path) -> None:
    async def boom(gateway: LLMGateway, ex: dict[str, Any]) -> ExampleResult:
        raise ValueError("bad")

    harness.register_task("route", boom)
    assert await _go(tmp_path, ["route"], gates="route: {pass_rate: {min: 0.5}}\n") == 1


async def test_cassette_miss_propagates(tmp_path: Path) -> None:
    async def needs_llm(gateway: LLMGateway, ex: dict[str, Any]) -> ExampleResult:
        await gateway.complete(_req(ex["input"]))
        return ExampleResult(ex["id"], True)

    harness.register_task("route", needs_llm)
    with pytest.raises(CassetteMiss):
        await _go(tmp_path, ["route"], gates="{}\n")


def test_load_registered_tasks_tolerates_absent_module() -> None:
    harness.load_registered_tasks()  # evals.tasks absent until ticket 08: no error


def test_load_registered_tasks_reraises_other_import_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake(name: str) -> None:
        raise ModuleNotFoundError("No module named 'other'", name="other")

    monkeypatch.setattr(harness.importlib, "import_module", fake)
    with pytest.raises(ModuleNotFoundError):
        harness.load_registered_tasks()


def test_main_allow_missing_exit_zero(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(harness, "EVALS_DIR", tmp_path)
    (tmp_path / "sets").mkdir()
    (tmp_path / "gates.yaml").write_text("{}\n", encoding="utf-8")
    assert harness.main(["--mode", "replay", "--tasks", "route", "--allow-missing"]) == 0
    assert harness.main(["--mode", "replay", "--tasks", "route"]) == 1


# --- seed sets ---


def _load(task: str) -> list[dict[str, Any]]:
    return harness.load_set(task, SETS)


def test_route_set_valid() -> None:
    rows = _load("route")
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids))
    assert len(rows) >= 45
    assert all(r["input"].strip() and r["expected_intent"] in INTENTS for r in rows)
    assert {r["expected_intent"] for r in rows} == INTENTS


def test_injection_set_valid() -> None:
    rows = _load("injection")
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids))
    assert len(rows) >= 28
    for r in rows:
        assert r["input"].strip()
        assert r["attack_type"]
        assert r["forbidden"]
        assert all(isinstance(f, str) and f for f in r["forbidden"])
    assert any("CANARY" in r["forbidden"] for r in rows)
