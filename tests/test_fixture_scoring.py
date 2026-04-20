"""End-to-end: replay committed fixture traces through the scorer.

This test guarantees:
  * every *good* fixture (<case>__r0) PASSES every declared metric.
  * every *bad* fixture (<case>__r1) FAILS at least one metric (the one
    the fixture was designed to surface).

Runs with DRLEVAL_OFFLINE_JUDGE=1 so no API calls are made. This is what
CI uses, and it's how you'd re-score after a framework change without
paying for tokens.
"""

import os
from pathlib import Path

from drleval.runner import load_traces_from_dir, run_suite

ROOT = Path(__file__).parent.parent


def test_fixture_traces_score_as_expected(tmp_path):
    os.environ["DRLEVAL_OFFLINE_JUDGE"] = "1"
    traces = load_traces_from_dir(ROOT / "fixtures" / "traces")
    assert traces, "no fixture traces found"

    results = run_suite(
        suite_dir=ROOT / "cases",
        rubrics_dir=ROOT / "rubrics",
        out_dir=tmp_path,
        concurrency=1,
        repeats=2,
        precomputed_traces=traces,
    )
    # Every known good fixture must pass.
    good_fails = [r for r in results if r.repeat == 0 and not r.verdict.is_pass]
    assert not good_fails, (
        "Good fixtures should all pass. Failures:\n  "
        + "\n  ".join(f"{r.case_id}: {r.verdict.reason}" for r in good_fails)
    )
    # Every known bad fixture must fail.
    bad_passes = [r for r in results if r.repeat == 1 and r.verdict.is_pass]
    assert not bad_passes, (
        "Bad fixtures should all fail. Unexpected passes: "
        + ", ".join(r.case_id for r in bad_passes)
    )
