"""Parallel case runner with retries on transient errors only.

- Concurrency is bounded by a `concurrent.futures.ThreadPoolExecutor`. The
  agent's Anthropic calls are network-bound, so threads are the right model
  (no GIL contention).
- Transient errors (429 / 5xx / network) are retried with exponential
  backoff + jitter. Assertion failures NEVER trigger a retry — that's a
  bug in the agent, not flakiness, and hiding it would be malpractice.
- `--repeats N` reruns each case N times and surfaces pass-rate + variance.
  We never hide a flaky case behind a mean score.
"""

from __future__ import annotations

import concurrent.futures as cf
import json
import os
import random
import time
import traceback
from pathlib import Path
from typing import Any

from drleval.scorer import score_case
from drleval.suite import load_suite
from drleval.types import Case, CaseResult, Verdict, ERROR


# Patterns in an exception string that mean "retry".
TRANSIENT_MARKERS = (
    "429",
    "rate_limit",
    "rate limit",
    "Overloaded",
    "overloaded",
    "500",
    "502",
    "503",
    "504",
    "APIStatusError",
    "APIConnectionError",
    "ReadTimeout",
    "Timeout",
    "Connection reset",
    "connection reset",
)


def _is_transient(exc: BaseException) -> bool:
    msg = f"{type(exc).__name__}: {exc}"
    return any(m in msg for m in TRANSIENT_MARKERS)


def _run_agent_with_retries(
    question: str,
    *,
    max_attempts: int = 4,
    base_delay: float = 2.0,
) -> dict[str, Any]:
    """Call the shipped agent loop, retrying on transient failures only.

    Returns the trace dict. On unrecoverable error, returns a trace with
    `stopped_reason = 'error'` so scoring still runs (and fails cleanly).
    """
    from agent_under_test.agent import run_agent  # late import: avoids import-time API-key check

    last_exc: BaseException | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            result = run_agent(question)
            return result.to_dict()
        except Exception as e:
            last_exc = e
            if attempt >= max_attempts or not _is_transient(e):
                # Assertion failures never raise from the agent — anything
                # that ends up here is a real infra / key problem. Surface it.
                return {
                    "run_id": "",
                    "question": question,
                    "model": "",
                    "messages": [],
                    "final_answer": None,
                    "citations": [],
                    "stopped_reason": "error",
                    "total_tokens": {"input": 0, "output": 0},
                    "cost_usd": 0.0,
                    "wall_time_ms": 0,
                    "error": f"{type(e).__name__}: {e}\n{traceback.format_exc()}",
                }
            delay = base_delay * (2 ** (attempt - 1))
            # Small jitter avoids thundering-herd retries when many cases hit
            # the same rate limit simultaneously.
            delay += random.uniform(0, base_delay)
            time.sleep(delay)
    # Should be unreachable.
    return {
        "run_id": "",
        "question": question,
        "messages": [],
        "final_answer": None,
        "citations": [],
        "stopped_reason": "error",
        "error": str(last_exc),
        "total_tokens": {"input": 0, "output": 0},
        "cost_usd": 0.0,
        "wall_time_ms": 0,
        "model": "",
    }


def _persist_trace(trace: dict[str, Any], out_dir: Path, case: Case, repeat: int) -> Path:
    trace_dir = out_dir / "traces"
    trace_dir.mkdir(parents=True, exist_ok=True)
    path = trace_dir / f"{case.id}__r{repeat}.json"
    with path.open("w") as f:
        json.dump(trace, f, indent=2, default=str)
    return path


def run_single(
    case: Case,
    rubrics_dir: Path,
    out_dir: Path,
    repeat: int,
    trace: dict[str, Any] | None = None,
) -> CaseResult:
    """Run one case. If `trace` is provided, skip the agent and just score."""
    if trace is None:
        trace = _run_agent_with_retries(case.input)
    trace_path = _persist_trace(trace, out_dir, case, repeat)
    try:
        cr = score_case(
            case,
            trace,
            rubrics_dir=rubrics_dir,
            repeat=repeat,
            trace_path=str(trace_path),
        )
    except Exception as e:
        cr = CaseResult(
            case_id=case.id,
            repeat=repeat,
            trace=trace,
            metrics=[],
            verdict=Verdict(ERROR, f"{type(e).__name__}: {e}"),
            duration_ms=int(trace.get("wall_time_ms") or 0),
            trace_path=str(trace_path),
        )
    return cr


def run_suite(
    *,
    suite_dir: str | Path,
    rubrics_dir: str | Path,
    out_dir: str | Path,
    concurrency: int = 4,
    repeats: int = 1,
    case_id: str | None = None,
    precomputed_traces: dict[str, dict[str, Any]] | None = None,
) -> list[CaseResult]:
    """Run `suite_dir` with up to `concurrency` workers, `repeats` each.

    If `precomputed_traces` is supplied (mapping f"{case_id}__r{repeat}" ->
    trace dict), the runner scores from those traces instead of calling the
    agent. This is how `score --traces ...` (fixture re-scoring) works.
    """
    suite = load_suite(suite_dir)
    if case_id is not None:
        suite = [c for c in suite if c.id == case_id]
        if not suite:
            raise KeyError(f"No case matched id={case_id!r}")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rubrics_dir = Path(rubrics_dir)

    if precomputed_traces is not None:
        # Only score (case, repeat) pairs for which a trace exists. Missing
        # repeats are a normal thing when fixtures only cover some variants.
        jobs: list[tuple[Case, int]] = []
        for c in suite:
            for r in range(repeats):
                key = f"{c.id}__r{r}"
                if key in precomputed_traces or (r == 0 and c.id in precomputed_traces):
                    jobs.append((c, r))
    else:
        jobs = [(c, r) for c in suite for r in range(repeats)]
    results: list[CaseResult] = []

    def _work(case: Case, repeat: int) -> CaseResult:
        trace = None
        if precomputed_traces is not None:
            trace = (
                precomputed_traces.get(f"{case.id}__r{repeat}")
                or (precomputed_traces.get(case.id) if repeat == 0 else None)
            )
            if trace is None:
                return CaseResult(
                    case_id=case.id,
                    repeat=repeat,
                    trace={},
                    metrics=[],
                    verdict=Verdict(ERROR, f"no precomputed trace for {case.id}"),
                    duration_ms=0,
                    trace_path="",
                )
        return run_single(case, rubrics_dir, out_dir, repeat, trace=trace)

    if concurrency <= 1 or len(jobs) <= 1:
        for case, repeat in jobs:
            results.append(_work(case, repeat))
    else:
        with cf.ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {pool.submit(_work, c, r): (c, r) for c, r in jobs}
            for fut in cf.as_completed(futures):
                results.append(fut.result())

    results.sort(key=lambda r: (r.case_id, r.repeat))

    # Persist a single report.json.
    from drleval.reporter import write_run_report  # local import to dodge cycle

    write_run_report(out_dir, results, suite_dir=str(suite_dir), repeats=repeats)
    return results


def load_traces_from_dir(trace_dir: str | Path) -> dict[str, dict[str, Any]]:
    """Load `{case_id__r{n}: trace}` from any directory of JSON trace files.

    Accepts either `<case_id>__r<n>.json` (our format) or `<case_id>.json`
    (simpler format — treated as repeat 0).
    """
    trace_dir = Path(trace_dir)
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(trace_dir.glob("*.json")):
        stem = p.stem
        with p.open() as f:
            trace = json.load(f)
        if "__r" in stem:
            out[stem] = trace
        else:
            out[f"{stem}__r0"] = trace
    return out
