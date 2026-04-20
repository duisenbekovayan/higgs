"""Render a run report to a single, zero-dependency HTML file.

Design goals:
  * One file per run. Open in a browser, no server.
  * Human should find the failing step in under 30 seconds.
  * Each case is a collapsible card. Each message in the trace is a
    collapsible row. Tool I/O expands inline. Failing metrics/assertions
    show first and are color-coded.

The template is intentionally inline (no Jinja dependency at runtime) so the
viewer file is self-contained and easy to ship.
"""

from __future__ import annotations

import html
import json
from typing import Any


_CSS = """
  :root {
    --pass: #0a7f2e; --fail: #b3261e; --err: #b7560d; --skip: #555;
    --bg: #fafafa; --card: #fff; --muted: #666; --accent: #24292e;
    --border: #e1e4e8;
  }
  body { font: 14px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: #222; background: var(--bg); margin: 0; padding: 24px; }
  h1 { font-size: 20px; margin: 0 0 4px 0; }
  h2 { font-size: 15px; margin: 16px 0 8px 0; color: var(--accent); }
  .subtle { color: var(--muted); font-size: 12px; }
  .pill { display: inline-block; padding: 2px 8px; border-radius: 10px; font-weight: 600; font-size: 12px; color: #fff; }
  .pill.pass { background: var(--pass); }
  .pill.fail { background: var(--fail); }
  .pill.error { background: var(--err); }
  .pill.skip { background: var(--skip); }
  .agg { display: grid; grid-template-columns: repeat(auto-fill,minmax(180px,1fr)); gap: 8px; margin-bottom: 16px; }
  .agg .box { background: var(--card); border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; }
  .agg .box .k { color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: .04em; }
  .agg .box .v { font-size: 18px; font-weight: 600; }
  details.case { background: var(--card); border: 1px solid var(--border); border-radius: 6px; margin-bottom: 10px; padding: 10px 14px; }
  details.case > summary { cursor: pointer; font-weight: 600; list-style: none; }
  details.case > summary::-webkit-details-marker { display: none; }
  details.case[data-status="fail"] { border-left: 4px solid var(--fail); }
  details.case[data-status="pass"] { border-left: 4px solid var(--pass); }
  details.case[data-status="error"] { border-left: 4px solid var(--err); }
  .metric-row { margin: 6px 0; padding: 6px 10px; border-radius: 4px; background: #f6f8fa; }
  .metric-row.fail { background: #ffecec; }
  .metric-row.error { background: #fff5e6; }
  .assertion { margin-left: 14px; font-size: 12px; color: #444; }
  .assertion.fail { color: var(--fail); }
  .assertion.error { color: var(--err); }
  pre { background: #0d1117; color: #e6edf3; padding: 8px; border-radius: 4px; overflow-x: auto; font-size: 11px; white-space: pre-wrap; word-break: break-word; }
  .msg { margin: 6px 0; padding: 6px 10px; border-left: 3px solid var(--border); background: #f6f8fa; border-radius: 0 4px 4px 0; }
  .msg.assistant { border-color: #6f42c1; }
  .msg.tool { border-color: #0366d6; }
  .msg.user { border-color: #22863a; }
  .msg.system { border-color: #999; }
  details summary.tool { cursor: pointer; font-weight: 500; }
  .kv { display: inline-block; background: #eef; border-radius: 3px; padding: 1px 5px; font-size: 11px; margin-right: 4px; color: #333; }
  .q { font-size: 13px; color: #222; margin: 4px 0 10px 0; font-style: italic; }
"""


def _pill(status: str) -> str:
    s = (status or "").lower()
    return f'<span class="pill {s}">{html.escape(s or "unknown")}</span>'


def _fmt_json(obj: Any) -> str:
    return html.escape(json.dumps(obj, indent=2, default=str))


def _render_message(msg: dict[str, Any]) -> str:
    role = msg.get("role", "?")
    css = html.escape(role)
    if role == "assistant":
        txt = html.escape(msg.get("text") or "")
        calls = msg.get("tool_calls") or []
        calls_html = ""
        for c in calls:
            calls_html += (
                f'<details><summary class="tool">'
                f'<span class="kv">{html.escape(c.get("name", ""))}</span>'
                f'id={html.escape(c.get("id", ""))}'
                f'</summary><pre>{_fmt_json(c.get("args"))}</pre></details>'
            )
        latency = msg.get("latency_ms", 0)
        return (
            f'<div class="msg {css}"><b>assistant</b> '
            f'<span class="subtle">{latency}ms</span>'
            f'<div>{txt}</div>{calls_html}</div>'
        )
    if role == "tool":
        name = html.escape(msg.get("name", ""))
        content = msg.get("content")
        pretty = (
            html.escape(content)
            if isinstance(content, str)
            else _fmt_json(content)
        )
        latency = msg.get("latency_ms", 0)
        return (
            f'<div class="msg {css}"><b>tool: {name}</b> '
            f'<span class="subtle">{latency}ms</span>'
            f'<details><summary class="tool">show result</summary>'
            f'<pre>{pretty}</pre></details></div>'
        )
    # user/system/other
    content = msg.get("content", "")
    pretty = html.escape(content) if isinstance(content, str) else _fmt_json(content)
    return f'<div class="msg {css}"><b>{html.escape(role)}</b><pre>{pretty}</pre></div>'


def _render_case(r: dict[str, Any]) -> str:
    verdict = r.get("verdict", {}) or {}
    status = verdict.get("status", "unknown")
    case_id = html.escape(r.get("case_id", ""))
    repeat = r.get("repeat", 0)
    trace = r.get("trace", {}) or {}
    q = html.escape(trace.get("question") or "")
    ans = html.escape(trace.get("final_answer") or "")
    reason = html.escape(verdict.get("reason") or "")
    stopped = html.escape(trace.get("stopped_reason") or "")

    metrics_html = ""
    for m in r.get("metrics", []):
        mv = m.get("verdict", {}) or {}
        mstatus = mv.get("status", "")
        cls = mstatus if mstatus in ("fail", "error") else ""
        assertions_html = ""
        # Failing assertions first.
        ax = sorted(
            m.get("assertions", []),
            key=lambda a: 0 if a.get("status") in ("fail", "error") else 1,
        )
        for a in ax:
            s = a.get("status", "")
            extra = ""
            if a.get("judge_rationale"):
                extra = (
                    f'<details><summary>judge rationale</summary>'
                    f'<pre>{html.escape(a.get("judge_rationale",""))}</pre></details>'
                )
            assertions_html += (
                f'<div class="assertion {s}">{_pill(s)} '
                f'<b>{html.escape(a.get("name",""))}</b> '
                f'<span class="subtle">{html.escape(a.get("kind",""))}</span> '
                f'— {html.escape(a.get("reason",""))}{extra}</div>'
            )
        metrics_html += (
            f'<div class="metric-row {cls}">{_pill(mstatus)} '
            f'<b>{html.escape(m.get("metric",""))}</b> '
            f'<span class="subtle">{html.escape(mv.get("reason","") or "")}</span>'
            f'{assertions_html}</div>'
        )

    messages_html = "".join(_render_message(m) for m in trace.get("messages", []))
    tokens = trace.get("total_tokens", {}) or {}
    cost = float(trace.get("cost_usd") or 0.0)
    wall = int(trace.get("wall_time_ms") or 0)
    meta = (
        f'<span class="kv">{stopped}</span>'
        f'<span class="kv">in:{tokens.get("input",0)}/out:{tokens.get("output",0)} tok</span>'
        f'<span class="kv">${cost:.4f}</span>'
        f'<span class="kv">{wall}ms</span>'
    )

    return (
        f'<details class="case" data-status="{html.escape(status)}"'
        f'{" open" if status != "pass" else ""}>'
        f'<summary>{_pill(status)} <b>{case_id}</b> '
        f'<span class="subtle">repeat {repeat}</span> {meta} '
        f'<span class="subtle">{reason}</span></summary>'
        f'<div class="q">Q: {q}</div>'
        f'<div><b>Answer:</b> {ans}</div>'
        f'<h2>Metrics</h2>{metrics_html}'
        f'<h2>Trace</h2>{messages_html}'
        f'</details>'
    )


def render_report_html(report: dict[str, Any]) -> str:
    agg = report.get("aggregate", {}) or {}
    boxes = [
        ("runs passing", f"{agg.get('pass_runs',0)} / {agg.get('total_runs',0)}"),
        ("cases passing all repeats", f"{agg.get('cases_pass_all_repeats',0)} / {agg.get('total_cases',0)}"),
        ("p50 latency", f"{int(agg.get('latency_ms_p50',0))}ms"),
        ("p95 latency", f"{int(agg.get('latency_ms_p95',0))}ms"),
        ("total cost", f"${agg.get('total_cost_usd',0.0):.4f}"),
        ("mean tool calls", f"{agg.get('mean_tool_calls_per_run',0):.1f}"),
    ]
    agg_html = "".join(
        f'<div class="box"><div class="k">{html.escape(k)}</div><div class="v">{html.escape(str(v))}</div></div>'
        for k, v in boxes
    )
    cases_html = "".join(
        _render_case(r)
        for r in sorted(
            report.get("results", []),
            key=lambda r: (
                0 if r.get("verdict", {}).get("status") != "pass" else 1,
                r.get("case_id", ""),
                r.get("repeat", 0),
            ),
        )
    )
    flaky = agg.get("flakiness_per_case", {}) or {}
    flaky_rows = "".join(
        f'<li><code>{html.escape(cid)}</code>: {info["pass_count"]}/{info["total"]}</li>'
        for cid, info in sorted(flaky.items())
        if info.get("total", 0) > 1
    )
    flaky_html = (
        f"<h2>Flakiness (cases with repeats)</h2><ul>{flaky_rows}</ul>"
        if flaky_rows
        else ""
    )
    suite = html.escape(report.get("suite_dir", ""))
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>drleval report</title>
<style>{_CSS}</style></head><body>
<h1>Deep Research Lite — eval report</h1>
<div class="subtle">suite: <code>{suite}</code> · repeats: {report.get("repeats",1)}</div>
<h2>Aggregate</h2>
<div class="agg">{agg_html}</div>
{flaky_html}
<h2>Cases</h2>
{cases_html}
</body></html>
"""
