"""The reporter's diff flags regressions and is quiet on noise."""

from drleval.reporter import diff_reports


def _report(per_case: dict[str, tuple[int, int]]) -> dict:
    return {
        "aggregate": {
            "flakiness_per_case": {
                cid: {"pass_count": p, "total": t} for cid, (p, t) in per_case.items()
            }
        }
    }


def test_large_drop_is_a_regression():
    a = _report({"case_x": (5, 5), "case_y": (5, 5)})
    b = _report({"case_x": (5, 5), "case_y": (1, 5)})
    d = diff_reports(a, b)
    assert [r["case"] for r in d["regressions"]] == ["case_y"]
    assert not d["recoveries"]


def test_small_drop_is_flakiness_not_regression():
    a = _report({"c": (5, 5)})
    b = _report({"c": (4, 5)})
    d = diff_reports(a, b)
    assert not d["regressions"]
    assert [r["case"] for r in d["flakiness_changes"]] == ["c"]


def test_new_and_dropped_cases_tracked():
    a = _report({"gone": (5, 5), "keep": (5, 5)})
    b = _report({"new": (5, 5), "keep": (5, 5)})
    d = diff_reports(a, b)
    assert d["new_cases"] == ["new"]
    assert d["dropped_cases"] == ["gone"]
