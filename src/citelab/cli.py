"""citelab run, report and baseline. Exit 0 all clear, 1 a case failed or regressed, 2 usage."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from citelab import compare, compare_view, export, misses
from citelab.config import ConfigError, load_target
from citelab.gate import BaselineError, check, load_baseline, make_baseline, save_baseline
from citelab.lock import LockError
from citelab.record import RecordError, RunRecord, load_record, write_atomic
from citelab.runner import RunError, RunOptions, run_suite
from citelab.scorecard import render
from citelab.suites.catalog import SUITES

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2


def _parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="citelab", description=__doc__)
    sub = top.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run a suite against a target")
    run.add_argument(
        "--config",
        type=Path,
        required=True,
        help="target TOML (paths only); a scratch URL runs once at a time",
    )
    run.add_argument("--suite", default="contract", choices=sorted(SUITES))
    run.add_argument("--out", type=Path, default=Path("runs"), help="folder for run records")
    run.add_argument("--baseline", type=Path, help="fail when a case in it no longer passes")
    run.add_argument("--only", nargs="+", metavar="CASE", help="run only these case ids")
    report = sub.add_parser("report", help="write a side by side HTML scorecard")
    report.add_argument("records", nargs="+", type=Path, help="run.json files")
    report.add_argument("--out", type=Path, default=Path("scorecard.html"))
    report.add_argument("--baseline", type=Path, action="append", default=[], help="repeatable")
    cmp = sub.add_parser("compare", help="one table across providers (quality, red team)")
    cmp.add_argument("records", nargs="+", type=Path, help="run.json files")
    cmp.add_argument("--out", type=Path, help="also write the HTML scorecard here")
    cmp.add_argument(
        "--misses", action="store_true", help="also print the ids each provider missed"
    )
    exp = sub.add_parser("export", help="optional promptfoo and DeepEval files").add_subparsers(
        dest="tool", required=True
    )
    pf = exp.add_parser("promptfoo", help="a promptfoo config, tests and provider for any target")
    pf.add_argument("--out", type=Path, required=True, help="folder to write")
    pf.add_argument("--target", type=Path, help="target TOML the provider file will read")
    de = exp.add_parser("deepeval", help="DeepEval JSON array: asks the provider, so it holds text")
    de.add_argument("--config", type=Path, required=True, help="target TOML")
    de.add_argument("--out", type=Path, required=True, help="JSON file (holds document text)")
    de.add_argument("--force", action="store_true", help="replace an existing file")
    de.add_argument("--record", type=Path, help="a quality run.json: export only its questions")
    base = sub.add_parser("baseline", help="baseline files").add_subparsers(
        dest="action", required=True
    )
    accept = base.add_parser("accept", help="write a baseline from a run record")
    accept.add_argument("record", type=Path)
    accept.add_argument("--out", type=Path, required=True)
    return top


def _print_run(record: RunRecord) -> None:
    for c in record.cases:
        print(f"{c.id:<12} {c.outcome:<5} {c.reason}".rstrip())
    s = record.summary
    left = record.scratch["leftovers"]
    print(f"{record.provider['name']} contract {record.contract_version} run {record.run_id}: "
          f"{s['pass']} pass, {s['fail']} fail, {s['skip']} skip")  # fmt: skip
    if left:
        print(f"leftover documents (ids): {', '.join(left)}")


def _gate(record: RunRecord, path: Path) -> bool:
    result = check(record, load_baseline(path))
    for r in result.regressions:
        print(f"REGRESSION {r.case_id}: passed in the baseline, now {r.now} {r.reason}".rstrip())
    return result.ok


def _run(args: argparse.Namespace) -> int:
    if args.only and args.baseline:
        print("error: --only and --baseline cannot be combined", file=sys.stderr)
        return EXIT_USAGE
    options = RunOptions(args.out, args.suite, frozenset(args.only) if args.only else None)
    record, path = run_suite(load_target(args.config), options)
    _print_run(record)
    print(f"record: {path}")
    gate_ok = _gate(record, args.baseline) if args.baseline else True
    if compare.invalid([record]):
        print("INVALID RUN: over 20% of the cases ended in error, the numbers mean nothing")
    clean = record.summary["fail"] == 0 and not record.scratch["leftovers"]
    gate_ok = gate_ok and not compare.invalid([record])
    return EXIT_OK if clean and gate_ok else EXIT_FAILED


def _report(args: argparse.Namespace) -> int:
    records = [load_record(p) for p in args.records]
    baselines = {b.provider: b for b in map(load_baseline, args.baseline)}
    try:
        write_atomic(args.out, render(records, baselines))
    except OSError:
        raise RecordError("cannot write the scorecard") from None
    print(f"scorecard: {args.out}")
    return EXIT_OK


def _compare(args: argparse.Namespace) -> int:
    records = [load_record(p) for p in args.records]
    table = compare.build(records)
    if table is None:
        raise RecordError("no quality or redteam record to compare")
    print(compare_view.text(table))
    if args.misses:
        print("\n" + misses.text(compare.quality_runs(records)))
    if args.out:
        write_atomic(args.out, render(records))
        print(f"scorecard: {args.out}")
    return EXIT_FAILED if compare.invalid(records) else EXIT_OK


def _export(args: argparse.Namespace) -> int:
    if args.tool == "promptfoo":
        files = export.promptfoo(args.out, args.target)
    else:
        record = load_record(args.record) if args.record else None
        files = [export.deepeval(load_target(args.config), args.out, record, force=args.force)]
    print("\n".join(f"wrote {f}" for f in files))
    return EXIT_OK


def _accept(args: argparse.Namespace) -> int:
    baseline = make_baseline(load_record(args.record))
    save_baseline(args.out, baseline)
    print(f"baseline: {args.out} ({len(baseline.passing)} passing cases)")
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "run":
            return _run(args)
        commands = {"report": _report, "compare": _compare, "export": _export}
        return commands.get(args.command, _accept)(args)
    except (ConfigError, RunError, RecordError, BaselineError, LockError) as err:
        print(f"error: {err}", file=sys.stderr)
        return EXIT_USAGE
