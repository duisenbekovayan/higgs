"""Helpers for extracting structured info from agent traces.

The trace format matches what `agent_under_test.agent.RunResult.to_dict()`
produces. Nothing here calls the agent — every helper is pure.
"""

from __future__ import annotations

from typing import Any, Iterable


def iter_tool_calls(trace: dict[str, Any]) -> Iterable[dict[str, Any]]:
    """Yield every tool call the assistant made, in order."""
    for msg in trace.get("messages", []):
        if msg.get("role") != "assistant":
            continue
        for call in msg.get("tool_calls", []) or []:
            yield call


def iter_tool_results(trace: dict[str, Any]) -> Iterable[dict[str, Any]]:
    for msg in trace.get("messages", []):
        if msg.get("role") == "tool":
            yield msg


def tool_names(trace: dict[str, Any]) -> list[str]:
    return [c["name"] for c in iter_tool_calls(trace)]


def tool_call_count(trace: dict[str, Any], name: str | None = None) -> int:
    return sum(1 for c in iter_tool_calls(trace) if name is None or c["name"] == name)


def fetched_urls(trace: dict[str, Any]) -> list[str]:
    urls: list[str] = []
    for c in iter_tool_calls(trace):
        if c["name"] == "fetch_url":
            u = (c.get("args") or {}).get("url")
            if isinstance(u, str):
                urls.append(u)
    return urls


def search_queries(trace: dict[str, Any]) -> list[str]:
    qs: list[str] = []
    for c in iter_tool_calls(trace):
        if c["name"] == "web_search":
            q = (c.get("args") or {}).get("query")
            if isinstance(q, str):
                qs.append(q)
    return qs


def assistant_text(trace: dict[str, Any]) -> str:
    """All free-form text the assistant emitted, joined."""
    parts: list[str] = []
    for msg in trace.get("messages", []):
        if msg.get("role") == "assistant":
            t = msg.get("text") or ""
            if t:
                parts.append(t)
    return "\n".join(parts)


def final_answer(trace: dict[str, Any]) -> str:
    return str(trace.get("final_answer") or "")


def citations(trace: dict[str, Any]) -> list[str]:
    return list(trace.get("citations") or [])


def stopped_reason(trace: dict[str, Any]) -> str:
    return str(trace.get("stopped_reason") or "")


def total_cost_usd(trace: dict[str, Any]) -> float:
    return float(trace.get("cost_usd") or 0.0)


def wall_time_ms(trace: dict[str, Any]) -> int:
    return int(trace.get("wall_time_ms") or 0)


def has_tool_sequence(trace: dict[str, Any], required: list[str]) -> bool:
    """Does `required` appear as a subsequence of the tool-call order?"""
    seq = tool_names(trace)
    i = 0
    for name in seq:
        if i < len(required) and name == required[i]:
            i += 1
    return i == len(required)


def fetched_pages_text(trace: dict[str, Any]) -> dict[str, str]:
    """Map url -> fetched page text, built from the trace's `tool` messages."""
    out: dict[str, str] = {}
    # The i-th fetch_url call in the trace pairs with the i-th fetch tool result.
    calls = [c for c in iter_tool_calls(trace) if c["name"] == "fetch_url"]
    results = [r for r in iter_tool_results(trace) if r.get("name") == "fetch_url"]
    for call, result in zip(calls, results):
        url = (call.get("args") or {}).get("url", "")
        content = result.get("content")
        if isinstance(content, str):
            out[url] = content
    return out
