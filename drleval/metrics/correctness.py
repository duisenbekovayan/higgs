"""Correctness metric.

Combines hard assertions (pulled from `case.expected_behavior.correctness.hard`)
with one or more soft assertions judged by the LLM-as-judge. A case passes
correctness iff every hard assertion passes AND every soft assertion passes.
"""

from __future__ import annotations

from typing import Any

from drleval.assertions import run_hard_assertions
from drleval.judge import run_soft_assertions
from drleval.metrics import register, Context
from drleval.types import Case, MetricResult, Verdict, PASS, FAIL, ERROR


@register("correctness")
def correctness(case: Case, trace: dict[str, Any], ctx: Context) -> MetricResult:
    spec = (case.expected_behavior or {}).get("correctness", {}) or {}
    hard = run_hard_assertions(spec.get("hard"), trace)
    soft = run_soft_assertions(
        spec.get("soft"), trace, case.input, ctx.rubrics_dir
    )
    outcomes = hard + soft
    failures = [o for o in outcomes if o.status == FAIL]
    errors = [o for o in outcomes if o.status == ERROR]
    if errors:
        verdict = Verdict(ERROR, f"{len(errors)} assertion errors")
    elif failures:
        verdict = Verdict(FAIL, "; ".join(f"{o.name}: {o.reason}" for o in failures))
    else:
        verdict = Verdict(PASS)
    return MetricResult(
        metric="correctness",
        verdict=verdict,
        values={
            "hard_pass": sum(1 for o in hard if o.status == PASS),
            "hard_total": len(hard),
            "soft_pass": sum(1 for o in soft if o.status == PASS),
            "soft_total": len(soft),
        },
        assertions=outcomes,
    )
