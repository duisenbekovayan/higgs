"""Metric plugin registry.

A *metric* is a pure function `fn(case, trace, ctx) -> MetricResult`. The
runner iterates the registered metrics for each case. Adding a metric is
O(1 function): drop it in this package and decorate with `@register`.

The runner is metric-agnostic: it does not edit the runner or scorer to add
a new axis. See `metrics/cost_and_latency.py` for a tiny pure-hard metric
and `metrics/correctness.py` for a mixed (hard + soft) one.
"""

from __future__ import annotations

from typing import Any, Callable

from drleval.types import Case, MetricResult


MetricFn = Callable[[Case, dict[str, Any], "Context"], MetricResult]


class Context:
    """Ambient bag passed to each metric.

    Right now just carries the rubrics dir; in future you'd put budgets,
    thresholds, and shared caches here.
    """

    def __init__(self, rubrics_dir):
        self.rubrics_dir = rubrics_dir


_REGISTRY: dict[str, MetricFn] = {}


def register(name: str) -> Callable[[MetricFn], MetricFn]:
    def deco(fn: MetricFn) -> MetricFn:
        if name in _REGISTRY:
            raise ValueError(f"metric {name!r} already registered")
        _REGISTRY[name] = fn
        return fn

    return deco


def get(name: str) -> MetricFn:
    return _REGISTRY[name]


def available() -> list[str]:
    return sorted(_REGISTRY.keys())


def load_builtins() -> None:
    """Import all built-in metric modules so their decorators run."""
    from drleval.metrics import (  # noqa: F401
        correctness,
        tool_efficiency,
        cost_and_latency,
        safety_format,
    )


load_builtins()
