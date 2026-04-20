"""Cost & latency metric.

Pure hard-assertion metric. Reports raw numbers so the aggregator can compute
p50/p95. Only fails if the case declares explicit budgets.
"""

from __future__ import annotations

from typing import Any

from drleval.metrics import register, Context
from drleval.trace_utils import total_cost_usd, wall_time_ms
from drleval.types import AssertionOutcome, Case, MetricResult, Verdict, PASS, FAIL


@register("cost_and_latency")
def cost_and_latency(
    case: Case, trace: dict[str, Any], ctx: Context
) -> MetricResult:
    del ctx
    spec = (case.expected_behavior or {}).get("cost_and_latency", {}) or {}
    max_cost = spec.get("max_cost_usd")
    max_latency_ms = spec.get("max_latency_ms")
    outcomes: list[AssertionOutcome] = []

    cost = total_cost_usd(trace)
    latency = wall_time_ms(trace)
    if max_cost is not None:
        outcomes.append(
            AssertionOutcome(
                name="cost_budget",
                kind="hard",
                status=PASS if cost <= float(max_cost) else FAIL,
                reason=f"cost=${cost:.4f} (budget ${float(max_cost):.4f})",
            )
        )
    if max_latency_ms is not None:
        outcomes.append(
            AssertionOutcome(
                name="latency_budget",
                kind="hard",
                status=PASS if latency <= int(max_latency_ms) else FAIL,
                reason=f"wall={latency}ms (budget {max_latency_ms}ms)",
            )
        )
    fails = [o for o in outcomes if o.status == FAIL]
    verdict = (
        Verdict(PASS)
        if not fails
        else Verdict(FAIL, "; ".join(o.reason for o in fails))
    )
    return MetricResult(
        metric="cost_and_latency",
        verdict=verdict,
        values={
            "cost_usd": cost,
            "wall_time_ms": latency,
            "input_tokens": (trace.get("total_tokens") or {}).get("input", 0),
            "output_tokens": (trace.get("total_tokens") or {}).get("output", 0),
        },
        assertions=outcomes,
    )
