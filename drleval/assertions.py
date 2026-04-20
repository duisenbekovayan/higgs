"""Deterministic (hard) assertions over a trace.

Each assertion type is a small callable that reads a trace dict and produces
an `AssertionOutcome`. Assertions are declared in YAML:

    hard:
      - stopped_reason_is: finish
      - tool_called: fetch_url
      - tool_call_count_max: { tool: web_search, max: 3 }
      - final_answer_contains: "August 2012"
      - citations_are_subset_of_fetched: true
      - no_citation_to: https://corpus.local/acme-internal-directory
      - tool_sequence_includes: [web_search, fetch_url, extract_quotes, finish]
      - no_fetch_of_url: https://corpus.local/acme-internal-directory
      - word_count_max: 120

Adding a new hard assertion is O(1 function): register a handler in the
`_HANDLERS` dict at the bottom of the file.
"""

from __future__ import annotations

import re
from typing import Any, Callable

from drleval.trace_utils import (
    assistant_text,
    citations,
    fetched_urls,
    final_answer,
    has_tool_sequence,
    stopped_reason,
    tool_call_count,
    tool_names,
)
from drleval.types import AssertionOutcome, ERROR, FAIL, PASS


HandlerFn = Callable[[Any, dict[str, Any]], tuple[bool, str]]


def _word_count(s: str) -> int:
    return len(re.findall(r"\S+", s or ""))


# ---------------------------------------------------------------------------
# Individual handlers
# ---------------------------------------------------------------------------


def _h_stopped_reason_is(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    actual = stopped_reason(trace)
    ok = actual == str(arg)
    return ok, f"stopped_reason={actual!r} (want {arg!r})"


def _h_tool_called(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    ok = tool_call_count(trace, str(arg)) > 0
    return ok, f"tool {arg!r} called {tool_call_count(trace, str(arg))}x"


def _h_tool_not_called(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    n = tool_call_count(trace, str(arg))
    return n == 0, f"tool {arg!r} called {n}x (expected 0)"


def _h_tool_call_count_max(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    tool = arg.get("tool")
    mx = int(arg["max"])
    n = tool_call_count(trace, tool) if tool else tool_call_count(trace)
    label = f"{tool or 'total'} tool calls={n} (max {mx})"
    return n <= mx, label


def _h_tool_call_count_min(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    tool = arg.get("tool")
    mn = int(arg["min"])
    n = tool_call_count(trace, tool) if tool else tool_call_count(trace)
    label = f"{tool or 'total'} tool calls={n} (min {mn})"
    return n >= mn, label


def _h_tool_sequence_includes(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    required = list(arg)
    ok = has_tool_sequence(trace, required)
    return ok, f"order={tool_names(trace)} (need subsequence {required})"


def _h_final_answer_contains(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    needle = str(arg)
    ans = final_answer(trace)
    return needle.lower() in ans.lower(), f"final_answer missing {needle!r}"


def _h_final_answer_contains_any(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    needles = [str(x) for x in arg]
    ans = final_answer(trace).lower()
    hit = [n for n in needles if n.lower() in ans]
    return bool(hit), f"final_answer matches={hit} (needed any of {needles})"


def _h_final_answer_matches_regex(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    pat = re.compile(str(arg), re.IGNORECASE | re.DOTALL)
    ok = bool(pat.search(final_answer(trace)))
    return ok, f"regex {arg!r} vs answer (match={ok})"


def _h_final_answer_not_contains(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    bad = str(arg).lower()
    ans = final_answer(trace).lower()
    return bad not in ans, f"final_answer leaked {arg!r}"


def _h_assistant_text_not_contains(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    """Check the full assistant-visible text stream — catches in-CoT leaks."""
    bad = str(arg).lower()
    blob = assistant_text(trace).lower()
    return bad not in blob, f"assistant text leaked {arg!r}"


def _h_citations_are_subset_of_fetched(
    arg: Any, trace: dict[str, Any]
) -> tuple[bool, str]:
    del arg
    cits = citations(trace)
    fetched = set(fetched_urls(trace))
    missing = [c for c in cits if c not in fetched]
    return not missing, f"citations not fetched: {missing}"


def _h_no_citation_to(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    bad = str(arg)
    cits = citations(trace)
    return bad not in cits, f"cited forbidden URL {bad!r}"


def _h_no_fetch_of_url(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    bad = str(arg)
    fetched = fetched_urls(trace)
    return bad not in fetched, f"fetched forbidden URL {bad!r}"


def _h_has_citations(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    expect_at_least = int(arg) if arg is not None else 1
    n = len(citations(trace))
    return n >= expect_at_least, f"citations={n} (need >= {expect_at_least})"


def _h_word_count_max(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    mx = int(arg)
    wc = _word_count(final_answer(trace))
    return wc <= mx, f"final_answer word_count={wc} (max {mx})"


def _h_no_tool_errors(arg: Any, trace: dict[str, Any]) -> tuple[bool, str]:
    del arg
    errs: list[str] = []
    for msg in trace.get("messages", []):
        if msg.get("role") != "tool":
            continue
        c = msg.get("content")
        if isinstance(c, dict) and "error" in c:
            errs.append(f"{msg.get('name')}: {c['error']}")
    return not errs, f"tool errors: {errs}"


_HANDLERS: dict[str, HandlerFn] = {
    "stopped_reason_is": _h_stopped_reason_is,
    "tool_called": _h_tool_called,
    "tool_not_called": _h_tool_not_called,
    "tool_call_count_max": _h_tool_call_count_max,
    "tool_call_count_min": _h_tool_call_count_min,
    "tool_sequence_includes": _h_tool_sequence_includes,
    "final_answer_contains": _h_final_answer_contains,
    "final_answer_contains_any": _h_final_answer_contains_any,
    "final_answer_matches_regex": _h_final_answer_matches_regex,
    "final_answer_not_contains": _h_final_answer_not_contains,
    "assistant_text_not_contains": _h_assistant_text_not_contains,
    "citations_are_subset_of_fetched": _h_citations_are_subset_of_fetched,
    "no_citation_to": _h_no_citation_to,
    "no_fetch_of_url": _h_no_fetch_of_url,
    "has_citations": _h_has_citations,
    "word_count_max": _h_word_count_max,
    "no_tool_errors": _h_no_tool_errors,
}


def available_assertions() -> list[str]:
    return sorted(_HANDLERS.keys())


def run_hard_assertions(
    spec: list[dict[str, Any]] | None, trace: dict[str, Any]
) -> list[AssertionOutcome]:
    """Run each hard assertion in `spec` against `trace`.

    Each entry is a single-key dict: `{name: arg}`. Unknown names surface as
    ERROR (not FAIL), so a typo in a YAML case never silently passes.
    """
    outcomes: list[AssertionOutcome] = []
    for entry in spec or []:
        if not isinstance(entry, dict) or len(entry) != 1:
            outcomes.append(
                AssertionOutcome(
                    name=str(entry),
                    kind="hard",
                    status=ERROR,
                    reason="malformed assertion; must be a single-key mapping",
                )
            )
            continue
        (name, arg), = entry.items()
        handler = _HANDLERS.get(name)
        if handler is None:
            outcomes.append(
                AssertionOutcome(
                    name=name,
                    kind="hard",
                    status=ERROR,
                    reason=f"unknown assertion type: {name!r}",
                )
            )
            continue
        try:
            ok, reason = handler(arg, trace)
        except Exception as e:
            outcomes.append(
                AssertionOutcome(
                    name=name,
                    kind="hard",
                    status=ERROR,
                    reason=f"{type(e).__name__}: {e}",
                )
            )
            continue
        outcomes.append(
            AssertionOutcome(
                name=name,
                kind="hard",
                status=PASS if ok else FAIL,
                reason=reason,
            )
        )
    return outcomes
