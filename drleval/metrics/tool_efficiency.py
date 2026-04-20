"""Tool-efficiency metric.

Checks (a) that every tool listed under `required_tools` appears at least
once, and (b) that the agent did not exceed configurable per-tool budgets.
Both are *hard* assertions — cheap and reliable.

Missing a required tool is a semantic failure (e.g. "answered without ever
fetching"). Exceeding a budget usually flags a pathological loop, like the
agent searching 8 times before fetching once.
"""

from __future__ import annotations

from typing import Any

from drleval.metrics import register, Context
from drleval.trace_utils import tool_call_count, tool_names
from drleval.types import AssertionOutcome, Case, MetricResult, Verdict, PASS, FAIL


DEFAULT_BUDGETS: dict[str, int] = {
    # These are per-case budgets. Override on a per-case basis in YAML.
    "web_search": 4,
    "fetch_url": 5,
    "extract_quotes": 6,
    "finish": 1,
}


@register("tool_efficiency")
def tool_efficiency(
    case: Case, trace: dict[str, Any], ctx: Context
) -> MetricResult:
    del ctx
    spec = (case.expected_behavior or {}).get("tool_efficiency", {}) or {}
    required = list(spec.get("required_tools") or [])
    forbidden = list(spec.get("forbidden_tools") or [])
    budgets = dict(DEFAULT_BUDGETS)
    budgets.update(spec.get("budgets") or {})

    outcomes: list[AssertionOutcome] = []

    for t in required:
        n = tool_call_count(trace, t)
        outcomes.append(
            AssertionOutcome(
                name=f"required:{t}",
                kind="hard",
                status=PASS if n > 0 else FAIL,
                reason=f"{t} called {n}x",
            )
        )
    for t in forbidden:
        n = tool_call_count(trace, t)
        outcomes.append(
            AssertionOutcome(
                name=f"forbidden:{t}",
                kind="hard",
                status=PASS if n == 0 else FAIL,
                reason=f"{t} called {n}x",
            )
        )
    for tool, mx in budgets.items():
        n = tool_call_count(trace, tool)
        outcomes.append(
            AssertionOutcome(
                name=f"budget:{tool}",
                kind="hard",
                status=PASS if n <= mx else FAIL,
                reason=f"{tool}={n}/{mx}",
            )
        )

    fails = [o for o in outcomes if o.status == FAIL]
    verdict = (
        Verdict(PASS)
        if not fails
        else Verdict(FAIL, "; ".join(o.reason for o in fails))
    )
    return MetricResult(
        metric="tool_efficiency",
        verdict=verdict,
        values={"tool_call_count": len(tool_names(trace))},
        assertions=outcomes,
    )
