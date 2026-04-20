"""`python -m drleval.cli ...` — the only user-facing entry point.

Subcommands:
  run    — execute the suite (or a single case) against the live agent
  score  — re-score saved traces without calling the agent
  diff   — compare two runs and surface regressions
  list   — list cases / metrics / assertion types
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

from drleval import metrics as metrics_pkg
from drleval.assertions import available_assertions
from drleval.reporter import diff_reports, read_report, write_run_report
from drleval.runner import load_traces_from_dir, run_suite
from drleval.suite import load_suite


def _cmd_run(args: argparse.Namespace) -> int:
    results = run_suite(
        suite_dir=args.suite,
        rubrics_dir=args.rubrics,
        out_dir=args.out,
        concurrency=args.concurrency,
        repeats=args.repeats,
        case_id=args.case,
    )
    failed = sum(1 for r in results if not r.verdict.is_pass)
    print(
        f"\n{len(results)} runs / {failed} failing. "
        f"Report: {Path(args.out) / 'report.json'} "
        f"(HTML: {Path(args.out) / 'report.html'})"
    )
    return 0 if failed == 0 else 1


def _cmd_score(args: argparse.Namespace) -> int:
    traces = load_traces_from_dir(args.traces)
    if not traces:
        print(f"No trace files found in {args.traces!r}", file=sys.stderr)
        return 2
    results = run_suite(
        suite_dir=args.suite,
        rubrics_dir=args.rubrics,
        out_dir=args.out,
        concurrency=1,
        repeats=args.repeats,
        case_id=args.case,
        precomputed_traces=traces,
    )
    failed = sum(1 for r in results if not r.verdict.is_pass)
    print(
        f"\n{len(results)} runs scored, {failed} failing. "
        f"Report: {Path(args.out) / 'report.json'}"
    )
    return 0 if failed == 0 else 1


def _cmd_diff(args: argparse.Namespace) -> int:
    a = read_report(args.a)
    b = read_report(args.b)
    d = diff_reports(a, b)
    if args.json:
        print(json.dumps(d, indent=2))
        return 1 if d["regressions"] else 0

    def _fmt(rows: list[dict], kind: str) -> str:
        if not rows:
            return f"  (no {kind})"
        return "\n".join(
            f"  {r['case']}: {r['before']:.2f} -> {r['after']:.2f}" for r in rows
        )

    print(f"Baseline: {args.a}")
    print(f"Candidate: {args.b}")
    print("\nRegressions:")
    print(_fmt(d["regressions"], "regressions"))
    print("\nRecoveries:")
    print(_fmt(d["recoveries"], "recoveries"))
    print("\nFlakiness changes:")
    print(_fmt(d["flakiness_changes"], "flakiness changes"))
    if d["new_cases"]:
        print("\nNew cases:", ", ".join(d["new_cases"]))
    if d["dropped_cases"]:
        print("\nDropped cases:", ", ".join(d["dropped_cases"]))
    return 1 if d["regressions"] else 0


def _cmd_list(args: argparse.Namespace) -> int:
    if args.what == "cases":
        for c in load_suite(args.suite):
            tags = ",".join(c.tags) if c.tags else "-"
            print(f"{c.id:<40} tags={tags}  input={c.input!r}")
    elif args.what == "metrics":
        for m in metrics_pkg.available():
            print(m)
    elif args.what == "assertions":
        for a in available_assertions():
            print(a)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="drleval")
    sub = p.add_subparsers(dest="cmd", required=True)

    common_suite = {
        "args": ["--suite"],
        "kwargs": {"default": "cases", "help": "directory of YAML cases"},
    }
    common_rubrics = {
        "args": ["--rubrics"],
        "kwargs": {"default": "rubrics", "help": "directory of rubric YAML files"},
    }

    r = sub.add_parser("run", help="Run the suite against the live agent")
    r.add_argument(*common_suite["args"], **common_suite["kwargs"])
    r.add_argument(*common_rubrics["args"], **common_rubrics["kwargs"])
    r.add_argument("--out", default="runs/latest")
    r.add_argument("--concurrency", type=int, default=4)
    r.add_argument("--repeats", type=int, default=1)
    r.add_argument("--case", default=None, help="only run this case id")
    r.set_defaults(fn=_cmd_run)

    s = sub.add_parser("score", help="Re-score cached traces offline")
    s.add_argument(*common_suite["args"], **common_suite["kwargs"])
    s.add_argument(*common_rubrics["args"], **common_rubrics["kwargs"])
    s.add_argument("--traces", required=True, help="directory of trace json files")
    s.add_argument("--out", default="runs/scored")
    s.add_argument("--repeats", type=int, default=1)
    s.add_argument("--case", default=None)
    s.set_defaults(fn=_cmd_score)

    d = sub.add_parser("diff", help="Diff two run reports")
    d.add_argument("--a", required=True, help="baseline run dir or report.json")
    d.add_argument("--b", required=True, help="candidate run dir or report.json")
    d.add_argument("--json", action="store_true")
    d.set_defaults(fn=_cmd_diff)

    ls = sub.add_parser("list", help="List cases / metrics / assertion types")
    ls.add_argument("what", choices=["cases", "metrics", "assertions"])
    ls.add_argument(*common_suite["args"], **common_suite["kwargs"])
    ls.set_defaults(fn=_cmd_list)

    return p


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
