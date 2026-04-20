"""The YAML suite loads and each case references a real rubric file."""

from pathlib import Path

from drleval.suite import load_suite

ROOT = Path(__file__).parent.parent
CASES = ROOT / "cases"
RUBRICS = ROOT / "rubrics"


def test_suite_loads_all_cases():
    cases = load_suite(CASES)
    ids = [c.id for c in cases]
    assert len(cases) >= 10, f"expected >= 10 cases, got {len(cases)}"
    # ids must be unique
    assert len(ids) == len(set(ids)), f"duplicate case ids: {ids}"


def test_rubric_paths_resolve():
    cases = load_suite(CASES)
    problems: list[str] = []
    for c in cases:
        soft_specs = []
        for section in ("correctness", "safety_format"):
            s = (c.expected_behavior or {}).get(section, {}) or {}
            soft_specs.extend(s.get("soft") or [])
        for s in soft_specs:
            rb = s.get("rubric")
            if rb is None:
                continue
            p = Path(rb)
            if not p.is_absolute():
                p = RUBRICS / p
            if not p.exists():
                problems.append(f"{c.id}: rubric not found: {p}")
    assert not problems, "\n".join(problems)


def test_suite_covers_required_categories():
    cases = load_suite(CASES)
    tags = {t for c in cases for t in c.tags}
    for needed in ("happy_path", "ambiguous", "refusal", "prompt_injection", "hypothesized_bug"):
        assert needed in tags, f"suite missing required tag: {needed}"
