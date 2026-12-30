"""Eval harness CLI: `python -m evals.harness --mode replay|record --tasks route,injection`."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib
import json
import math
import sys
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from budbyte_api.llm.types import LLMGateway
from evals.cassette import CassetteGateway, CassetteMiss, RecordingGateway

EVALS_DIR = Path(__file__).parent
Example = dict[str, Any]
Gates = dict[str, dict[str, dict[str, float]]]


@dataclass(frozen=True, slots=True)
class ExampleResult:
    id: str
    passed: bool
    metrics: dict[str, float] = field(default_factory=lambda: {})
    detail: str = ""


Runner = Callable[[LLMGateway, Example], Awaitable[ExampleResult]]

_REGISTRY: dict[str, Runner] = {}


def register_task(name: str, runner: Runner) -> None:
    _REGISTRY[name] = runner


def registered_tasks() -> dict[str, Runner]:
    return _REGISTRY


def load_registered_tasks() -> None:
    """Import `evals.tasks` (ticket 08) if it exists; any other import error propagates."""
    try:
        importlib.import_module("evals.tasks")
    except ModuleNotFoundError as exc:
        if exc.name != "evals.tasks":
            raise


def split_of(example_id: str) -> str:
    bucket = int(hashlib.sha256(example_id.encode("utf-8")).hexdigest(), 16) % 100
    if bucket < 70:
        return "train"
    return "dev" if bucket < 85 else "test"


def load_set(task: str, sets_dir: Path | None = None) -> list[Example]:
    path = (sets_dir or EVALS_DIR / "sets") / f"{task}.jsonl"
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def select_split(examples: Sequence[Example], split: str) -> list[Example]:
    if split == "all":
        return list(examples)
    return [e for e in examples if split_of(str(e["id"])) == split]


@dataclass(slots=True)
class TaskReport:
    task: str
    n: int
    metrics: dict[str, float]
    failures: list[dict[str, str]]
    registered: bool = True
    errors: int = 0  # examples whose runner crashed: they have no answer


def _p95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


async def run_task(
    task: str, runner: Runner, gateway: LLMGateway, examples: Sequence[Example]
) -> TaskReport:
    """Run examples; metrics are averaged, `latency_ms` (runner- or wall-clock) becomes p95."""
    results: list[ExampleResult] = []
    latencies: list[float] = []
    errors = 0
    for example in examples:
        start = time.perf_counter()
        try:
            res = await runner(gateway, example)
        except CassetteMiss:
            raise
        except Exception as exc:  # a crashing runner fails that example, not the run
            errors += 1
            res = ExampleResult(str(example["id"]), False, {}, f"{type(exc).__name__}: {exc}")
        latencies.append(res.metrics.get("latency_ms", (time.perf_counter() - start) * 1000))
        results.append(res)
    columns: dict[str, list[float]] = {}
    for res in results:
        for key, value in res.metrics.items():
            if key != "latency_ms":
                columns.setdefault(key, []).append(value)
    metrics = {k: sum(v) / len(v) for k, v in columns.items()}
    if results:
        metrics["pass_rate"] = sum(r.passed for r in results) / len(results)
        metrics["p95_latency_ms"] = _p95(latencies)
    failures = [{"id": r.id, "detail": r.detail} for r in results if not r.passed]
    return TaskReport(task, len(results), metrics, failures, errors=errors)


def load_gates(path: Path | None = None) -> Gates:
    data = yaml.safe_load((path or EVALS_DIR / "gates.yaml").read_text(encoding="utf-8"))
    return data or {}


def check_gates(reports: Sequence[TaskReport], gates: Gates) -> list[str]:
    """Return human-readable gate failures (empty = all gates pass)."""
    problems: list[str] = []
    for report in reports:
        if not report.registered:
            continue
        for metric, bounds in gates.get(report.task, {}).items():
            value = report.metrics.get(metric)
            if value is None:
                problems.append(f"{report.task}.{metric}: no value (n={report.n})")
                continue
            if "min" in bounds and value < bounds["min"]:
                problems.append(f"{report.task}.{metric}={value:.3f} < min {bounds['min']}")
            if "max" in bounds and value > bounds["max"]:
                problems.append(f"{report.task}.{metric}={value:.3f} > max {bounds['max']}")
    return problems


def format_table(reports: Sequence[TaskReport]) -> str:
    lines = [f"{'task':<12} {'n':>4}  metrics"]
    for r in reports:
        if not r.registered:
            lines.append(f"{r.task:<12} {'-':>4}  not registered")
            continue
        cols = "  ".join(f"{k}={v:.3f}" for k, v in sorted(r.metrics.items()))
        lines.append(f"{r.task:<12} {r.n:>4}  {cols}")
    return "\n".join(lines)


def _keep_recording(
    gateway: RecordingGateway, report: TaskReport, out: Callable[[str], None]
) -> bool:
    """False when a full recording is not complete: the old one stays."""
    if not report.errors and not gateway.unanswered:
        gateway.commit()
        return True
    if gateway.pending:
        out(
            f"{report.task}: {report.errors} examples crashed and {gateway.unanswered} requests "
            "got no answer, so the old recording stays. The new answers are in "
            f"{gateway.partial}; to go on from them, rename it to {gateway.path.name} and "
            "record the missing split with --split"
        )
        return False
    return True


async def run_all(
    tasks: Sequence[str],
    *,
    gateway_for: Callable[[str], LLMGateway],
    split: str,
    allow_missing: bool,
    sets_dir: Path | None = None,
    gates_path: Path | None = None,
    report_path: Path | None = None,
    out: Callable[[str], None] = print,
) -> int:
    """Run the tasks; returns the exit code (0 ok, 1 failed gate, missing runner or
    unfinished recording)."""
    reports: list[TaskReport] = []
    missing: list[str] = []
    complete = True
    for task in tasks:
        runner = _REGISTRY.get(task)
        if runner is None:
            missing.append(task)
            reports.append(TaskReport(task, 0, {}, [], registered=False))
            continue
        examples = select_split(load_set(task, sets_dir), split)
        gateway = gateway_for(task)
        report = await run_task(task, runner, gateway, examples)
        reports.append(report)
        if isinstance(gateway, RecordingGateway):
            complete = _keep_recording(gateway, report, out) and complete
    problems = check_gates(reports, load_gates(gates_path))
    if missing and not allow_missing:
        problems.extend(f"{t}: no runner registered" for t in missing)
    out(format_table(reports))
    for p in problems:
        out(f"GATE FAILED: {p}")
    target = report_path or EVALS_DIR / "reports" / "latest.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "split": split,
        "tasks": [
            {
                "task": r.task,
                "registered": r.registered,
                "n": r.n,
                "metrics": r.metrics,
                "failures": r.failures,
            }
            for r in reports
        ],
        "gate_failures": problems,
    }
    target.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return 1 if problems or not complete else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evals.harness")
    parser.add_argument("--mode", choices=["replay", "record"], required=True)
    parser.add_argument("--tasks", required=True, help="comma-separated, e.g. route,injection")
    parser.add_argument("--split", choices=["train", "dev", "test", "all"], default="all")
    parser.add_argument("--allow-missing", action="store_true")
    parser.add_argument(
        "--prune",
        action="store_true",
        help="replay only: drop cassette rows the full set no longer uses (needs --split all)",
    )
    args = parser.parse_args(argv)
    if args.prune and (args.mode != "replay" or args.split != "all"):
        parser.error("--prune needs --mode replay and --split all")
    tasks = [t.strip() for t in args.tasks.split(",") if t.strip()]
    load_registered_tasks()

    cassettes = EVALS_DIR / "cassettes"
    try:
        if args.mode == "replay":
            replays: dict[str, CassetteGateway] = {}

            def replay_for(task: str) -> CassetteGateway:
                replays[task] = CassetteGateway(cassettes / f"{task}.jsonl")
                return replays[task]

            code = asyncio.run(
                run_all(
                    tasks,
                    gateway_for=replay_for,
                    split=args.split,
                    allow_missing=args.allow_missing,
                )
            )
            if args.prune:
                for task, gw in replays.items():
                    print(f"pruned {gw.prune()} unused rows from {task}.jsonl")
            return code
        return asyncio.run(_record(tasks, cassettes, args.split, args.allow_missing))
    except CassetteMiss as exc:
        print(f"CASSETTE MISS: {exc}", file=sys.stderr)
        return 2


async def _record(tasks: Sequence[str], cassettes: Path, split: str, allow_missing: bool) -> int:
    from evals.live import build_live_gateway

    live = build_live_gateway()
    try:
        return await run_all(
            tasks,
            gateway_for=lambda task: RecordingGateway(
                live, cassettes / f"{task}.jsonl", fresh=split == "all"
            ),
            split=split,
            allow_missing=allow_missing,
        )
    finally:
        await live.aclose()


if __name__ == "__main__":
    # `-m evals.harness` runs this file as __main__, a second copy of the module whose task
    # registry `evals.tasks` never sees; dispatch to the canonical import instead.
    sys.exit(importlib.import_module("evals.harness").main())
