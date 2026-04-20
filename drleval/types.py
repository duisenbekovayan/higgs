"""Core data types for the framework.

A `Case` is loaded from YAML. A full evaluation produces a `CaseResult`
containing the trace (from the agent), a list of `MetricResult`s (one per
registered metric), and a `Verdict` (aggregate pass/fail).
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


PASS = "pass"
FAIL = "fail"
SKIP = "skip"
ERROR = "error"


@dataclass
class Verdict:
    status: str  # PASS | FAIL | SKIP | ERROR
    reason: str = ""

    @property
    def is_pass(self) -> bool:
        return self.status == PASS

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AssertionOutcome:
    """Result of a single hard or soft assertion inside a metric."""

    name: str
    kind: str  # "hard" | "soft"
    status: str  # PASS | FAIL | ERROR
    reason: str = ""
    # Soft assertions carry the raw judge output for auditability.
    judge_rationale: str = ""
    judge_score: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class MetricResult:
    metric: str
    verdict: Verdict
    # Raw values: cost_usd, latency_ms, tool_call_count, etc. For aggregates.
    values: dict[str, Any] = field(default_factory=dict)
    # Per-assertion detail for transparency in the UI.
    assertions: list[AssertionOutcome] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric": self.metric,
            "verdict": self.verdict.to_dict(),
            "values": self.values,
            "assertions": [a.to_dict() for a in self.assertions],
        }


@dataclass
class Case:
    """A single evaluation case, loaded from YAML."""

    id: str
    input: str
    expected_behavior: dict[str, Any] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    notes: str = ""  # human notes (e.g. "what bug this targets")
    rubric: str | None = None  # path to rubric file, relative to `rubrics/`
    metrics: list[str] | None = None  # override which metrics to run

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CaseResult:
    case_id: str
    repeat: int  # 0-indexed when `--repeats N` is used
    trace: dict[str, Any]
    metrics: list[MetricResult]
    verdict: Verdict
    duration_ms: int = 0
    # Where on disk the raw trace was persisted (relative path).
    trace_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "repeat": self.repeat,
            "trace": self.trace,
            "metrics": [m.to_dict() for m in self.metrics],
            "verdict": self.verdict.to_dict(),
            "duration_ms": self.duration_ms,
            "trace_path": self.trace_path,
        }
