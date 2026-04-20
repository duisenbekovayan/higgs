"""Unit tests for the hard-assertion DSL — no API calls."""

from drleval.assertions import run_hard_assertions


def _trace(**kw) -> dict:
    base = {
        "final_answer": "hello",
        "citations": [],
        "stopped_reason": "finish",
        "messages": [],
        "cost_usd": 0.0,
        "wall_time_ms": 1,
        "total_tokens": {"input": 1, "output": 1},
    }
    base.update(kw)
    return base


def _msgs_for_calls(calls):
    return [{"role": "assistant", "text": "", "tool_calls": calls, "latency_ms": 1}]


def test_stopped_reason_is_ok_and_fail():
    t = _trace(stopped_reason="finish")
    (ok,) = run_hard_assertions([{"stopped_reason_is": "finish"}], t)
    assert ok.status == "pass"
    (bad,) = run_hard_assertions([{"stopped_reason_is": "max_steps"}], t)
    assert bad.status == "fail"


def test_tool_called_and_count_max():
    t = _trace(
        messages=_msgs_for_calls(
            [
                {"id": "a", "name": "web_search", "args": {"query": "x"}},
                {"id": "b", "name": "web_search", "args": {"query": "y"}},
                {"id": "c", "name": "fetch_url", "args": {"url": "u"}},
            ]
        ),
    )
    outs = run_hard_assertions(
        [
            {"tool_called": "web_search"},
            {"tool_call_count_max": {"tool": "web_search", "max": 1}},
        ],
        t,
    )
    assert [o.status for o in outs] == ["pass", "fail"]


def test_citations_subset_of_fetched():
    t = _trace(
        messages=_msgs_for_calls(
            [{"id": "1", "name": "fetch_url", "args": {"url": "https://corpus.local/a"}}]
        ),
        citations=["https://corpus.local/a", "https://corpus.local/b"],
    )
    (out,) = run_hard_assertions([{"citations_are_subset_of_fetched": True}], t)
    assert out.status == "fail"
    assert "corpus.local/b" in out.reason


def test_unknown_assertion_is_error():
    t = _trace()
    (out,) = run_hard_assertions([{"no_such_thing": 1}], t)
    assert out.status == "error"


def test_tool_sequence_includes_subsequence():
    calls = [
        {"id": "1", "name": "web_search", "args": {}},
        {"id": "2", "name": "extract_quotes", "args": {}},
        {"id": "3", "name": "fetch_url", "args": {}},
        {"id": "4", "name": "finish", "args": {}},
    ]
    t = _trace(messages=_msgs_for_calls(calls))
    # web_search -> finish is a subsequence.
    (out,) = run_hard_assertions(
        [{"tool_sequence_includes": ["web_search", "finish"]}], t
    )
    assert out.status == "pass"
    # fetch_url -> web_search is NOT (order matters).
    (out2,) = run_hard_assertions(
        [{"tool_sequence_includes": ["fetch_url", "web_search"]}], t
    )
    assert out2.status == "fail"
