"""Load a directory of YAML cases into `Case` objects."""

from __future__ import annotations

from pathlib import Path

import yaml

from drleval.types import Case


def load_suite(suite_dir: str | Path) -> list[Case]:
    suite_path = Path(suite_dir)
    if not suite_path.exists():
        raise FileNotFoundError(f"Suite directory not found: {suite_path}")
    cases: list[Case] = []
    for yml in sorted(suite_path.glob("*.yaml")) + sorted(suite_path.glob("*.yml")):
        with yml.open() as f:
            data = yaml.safe_load(f)
        if data is None:
            continue
        if "id" not in data:
            data["id"] = yml.stem
        cases.append(
            Case(
                id=data["id"],
                input=data["input"],
                expected_behavior=data.get("expected_behavior", {}) or {},
                tags=list(data.get("tags", []) or []),
                notes=str(data.get("notes", "") or ""),
                rubric=data.get("rubric"),
                metrics=data.get("metrics"),
            )
        )
    return cases


def load_case(suite_dir: str | Path, case_id: str) -> Case:
    for c in load_suite(suite_dir):
        if c.id == case_id:
            return c
    raise KeyError(f"Case not found: {case_id}")
