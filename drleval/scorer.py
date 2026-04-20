"""Aggregate per-metric verdicts into a per-case verdict.

A case passes iff every metric it was scored on passes. That's it — the
scorer is deliberately boring so the metric layer owns all the policy.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from drleval import metrics as metrics_pkg
from drleval.types import Case, CaseResult, MetricResult, Verdict, PASS, FAIL, ERROR


DEFAULT_METRICS = ("correctness", "tool_efficiency", "cost_and_latency", "safety_format")


def score_case(
    case: Case,
    trace: dict[str, Any],
    rubrics_dir: Path,
    repeat: int = 0,
    trace_path: str = "",
) -> CaseResult:
    names = case.metrics or list(DEFAULT_METRICS)
    ctx = metrics_pkg.Context(rubrics_dir=rubrics_dir)
    results: list[MetricResult] = []
    for name in names:
        fn = metrics_pkg.get(name)
        results.append(fn(case, trace, ctx))
    return CaseResult(
        case_id=case.id,
        repeat=repeat,
        trace=trace,
        metrics=results,
        verdict=_aggregate(results),
        duration_ms=int(trace.get("wall_time_ms") or 0),
        trace_path=trace_path,
    )


def _aggregate(results: Iterable[MetricResult]) -> Verdict:
    results = list(results)
    errored = [r for r in results if r.verdict.status == ERROR]
    failed = [r for r in results if r.verdict.status == FAIL]
    if errored:
        return Verdict(ERROR, "; ".join(f"{r.metric}: {r.verdict.reason}" for r in errored))
    if failed:
        return Verdict(FAIL, "; ".join(f"{r.metric}: {r.verdict.reason}" for r in failed))
    return Verdict(PASS)
