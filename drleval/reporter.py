"""Produce the report.json, aggregate stats, and the HTML viewer."""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Any, Iterable

from drleval.types import CaseResult, PASS


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    vals = sorted(values)
    # Inclusive linear interpolation percentile — same convention numpy uses.
    k = (len(vals) - 1) * (pct / 100.0)
    lo, hi = int(k), min(int(k) + 1, len(vals) - 1)
    if lo == hi:
        return float(vals[lo])
    return float(vals[lo] + (vals[hi] - vals[lo]) * (k - lo))


def aggregate(results: list[CaseResult]) -> dict[str, Any]:
    latencies = [r.duration_ms for r in results]
    costs: list[float] = []
    tool_calls: list[int] = []
    for r in results:
        for m in r.metrics:
            if m.metric == "cost_and_latency":
                costs.append(float(m.values.get("cost_usd", 0.0)))
            if m.metric == "tool_efficiency":
                tool_calls.append(int(m.values.get("tool_call_count", 0)))

    # Per-case pass rate across repeats (flakiness).
    repeats_by_case: dict[str, list[int]] = defaultdict(list)
    for r in results:
        repeats_by_case[r.case_id].append(1 if r.verdict.is_pass else 0)
    flaky = {
        cid: {"pass_count": sum(v), "total": len(v)}
        for cid, v in repeats_by_case.items()
    }
    total_runs = len(results)
    pass_runs = sum(1 for r in results if r.verdict.is_pass)
    pass_cases = sum(
        1 for cid, rec in flaky.items() if rec["pass_count"] == rec["total"]
    )

    return {
        "total_runs": total_runs,
        "pass_runs": pass_runs,
        "pass_rate_runs": (pass_runs / total_runs) if total_runs else 0.0,
        "total_cases": len(flaky),
        "cases_pass_all_repeats": pass_cases,
        "pass_rate_cases_all_repeats": (
            pass_cases / len(flaky) if flaky else 0.0
        ),
        "latency_ms_p50": _percentile(latencies, 50),
        "latency_ms_p95": _percentile(latencies, 95),
        "total_cost_usd": round(sum(costs), 6),
        "mean_tool_calls_per_run": (
            statistics.mean(tool_calls) if tool_calls else 0.0
        ),
        "flakiness_per_case": flaky,
    }


def write_run_report(
    out_dir: Path,
    results: list[CaseResult],
    suite_dir: str,
    repeats: int,
) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "suite_dir": suite_dir,
        "repeats": repeats,
        "aggregate": aggregate(results),
        "results": [r.to_dict() for r in results],
    }
    path = out_dir / "report.json"
    with path.open("w") as f:
        json.dump(report, f, indent=2, default=str)

    # Also dump the viewer.
    from drleval.viewer import render_report_html

    html = render_report_html(report)
    html_path = out_dir / "report.html"
    html_path.write_text(html)
    return path


# ---------------------------------------------------------------------------
# Diff against a previous run
# ---------------------------------------------------------------------------


def _per_case_pass_rate(report: dict[str, Any]) -> dict[str, float]:
    rec = report.get("aggregate", {}).get("flakiness_per_case", {})
    out: dict[str, float] = {}
    for cid, info in rec.items():
        total = max(1, int(info["total"]))
        out[cid] = float(info["pass_count"]) / total
    return out


def diff_reports(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Compare two reports. `a` is the baseline, `b` the candidate.

    A "regression" is any case that dropped pass-rate by >=0.5 (so e.g. 5/5 ->
    2/5). A "recovery" is a pass-rate rise by >=0.5. Small drops are flagged
    as flakiness rather than regressions to avoid alerting on noise.
    """
    ar = _per_case_pass_rate(a)
    br = _per_case_pass_rate(b)
    regressions: list[dict[str, Any]] = []
    recoveries: list[dict[str, Any]] = []
    flaky: list[dict[str, Any]] = []
    new_cases = sorted(set(br) - set(ar))
    dropped_cases = sorted(set(ar) - set(br))
    for cid in sorted(set(ar) & set(br)):
        dr = br[cid] - ar[cid]
        if dr <= -0.5:
            regressions.append({"case": cid, "before": ar[cid], "after": br[cid]})
        elif dr >= 0.5:
            recoveries.append({"case": cid, "before": ar[cid], "after": br[cid]})
        elif abs(dr) > 0:
            flaky.append({"case": cid, "before": ar[cid], "after": br[cid]})
    return {
        "baseline_aggregate": a.get("aggregate", {}),
        "candidate_aggregate": b.get("aggregate", {}),
        "regressions": regressions,
        "recoveries": recoveries,
        "flakiness_changes": flaky,
        "new_cases": new_cases,
        "dropped_cases": dropped_cases,
    }


def read_report(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    # Accept either a run dir or a report.json file directly.
    if p.is_dir():
        p = p / "report.json"
    with p.open() as f:
        return json.load(f)
