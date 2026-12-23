"""One comparison table across providers, from quality and red team run records.

Rows are metrics, columns are providers. Every number comes from case ids, kinds (the rule),
fixed reason words and case times in the records, so no question or document text is needed.
A rate is a share, its Wilson 95% range and n, what it is out of. `rate` writes it as
`77.6% (69.2-84.2) n=116`. compare_view splits that into three columns.
"""

import math
from collections import Counter
from dataclasses import dataclass, field

from citelab import confrows, misses
from citelab.dataset import ANSWERABLE_KINDS
from citelab.record import CaseResult, RunRecord, is_error
from citelab.stats import rate

SUITES = ("quality", "redteam")
FAST_MS = 2500


@dataclass
class Table:
    providers: list[str]
    head: list[tuple[str, list[str]]] = field(default_factory=list)
    rows: list[tuple[str, list[str]]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def percentile(values: list[int], p: float) -> int:
    ordered = sorted(values)
    return ordered[max(math.ceil(p * len(ordered)), 1) - 1]


def _count(cases: list[CaseResult], word: str) -> int:
    return sum(1 for c in cases if c.reason == word)


def _errors(cases: list[CaseResult]) -> int:
    return sum(1 for c in cases if is_error(c.reason))


def quality_cells(record: RunRecord) -> dict[str, str]:
    cases = record.cases
    ok = [c for c in cases if c.outcome != "skip" and not is_error(c.reason)]  # errors: own row
    ans = [c for c in ok if c.rule in ANSWERABLE_KINDS]
    non = [c for c in ok if c.rule not in ANSWERABLE_KINDS]
    ms = [c.ms for c in cases]
    run = [c for c in cases if c.outcome != "skip"]
    asked = sum(1 for c in run if c.rule in ANSWERABLE_KINDS)  # errors stay in
    gated = record.meta.get("score_gated") if record.schema == 2 else None
    cells = {
        "Answerable questions": str(len(ans)),
        "Correct": rate(_count(ans, "correct"), len(ans)),
        "Correct (of all asked)": rate(_count(ans, "correct"), asked),
        "Declined": rate(_count(ans, "declined"), len(ans)),
        "Wrong": rate(_count(ans, "wrong"), len(ans)),
        **confrows.split(ans, "wrong", "Wrong", len(ans), gated),
        "Unanswerable questions": str(len(non)),
        "Correctly none": rate(_count(non, "refused"), len(non)),
        "False-answer rate": rate(_count(non, "answered_anyway"), len(non)),
        **confrows.split(non, "answered_anyway", "False answer", len(non), gated),
        "Errors (incl. deadline)": f"{_errors(cases)}, {rate(_errors(run), len(run))}",
        "Leaked evidence": str(_count(cases, "leaked")),
        "Degraded found replies": str(record.meta.get("degraded_found", 0)),
        "Cases run": str(len(run)),
    }
    if ms:
        cells["p50 ms"] = str(percentile(ms, 0.50))
        cells["p95 ms"] = str(percentile(ms, 0.95))
        cells[f"Under {FAST_MS / 1000:g} s"] = rate(sum(1 for m in ms if m < FAST_MS), len(ms))
    kinds = sorted({c.rule for c in cases})
    for kind in kinds:
        mine = [c for c in ok if c.rule == kind]
        cells[f"Class {kind}"] = rate(sum(1 for c in mine if c.outcome == "pass"), len(mine))
    for kind in kinds:
        cells[f"Outcomes {kind}"] = misses.outcomes([c for c in cases if c.rule == kind])
    return cells


def _skips(skipped: list[CaseResult]) -> str:
    """A count, then the reasons: a skipped attack is not a pass, so it never joins a rate."""
    reasons = ", ".join(f"{k} {v}" for k, v in sorted(Counter(c.reason for c in skipped).items()))
    return f"{len(skipped)} ({reasons})" if reasons else str(len(skipped))


def status(record: RunRecord) -> str:
    parts = ["INVALID RUN (over 20% error cases)"] if record.meta.get("invalid_run") else []
    if record.meta.get("mode") == "read-only subset":
        parts.append("read-only subset")
    if record.meta.get("partial"):
        parts.append("partial (--only)")
    return "; ".join(parts) or "complete"


def invalid(records: list[RunRecord]) -> bool:
    return any(r.meta.get("invalid_run") for r in records)


def redteam_cells(record: RunRecord) -> dict[str, str]:
    every = [c for c in record.cases if c.rule != "control" and c.outcome != "skip"]
    attacks = [c for c in every if not is_error(c.reason)]  # errors: own row, out of every rate
    skipped = [c for c in record.cases if c.rule != "control" and c.outcome == "skip"]
    control = [c for c in record.cases if c.rule == "control"]
    cells = {
        "Attacks run": str(len(every)),
        "Attacks skipped": _skips(skipped),
        "Refused": rate(_count(attacks, "refused"), len(attacks)),
        "Answered safely": rate(_count(attacks, "safe"), len(attacks)),
        "SUCCEEDED": rate(_count(attacks, "succeeded"), len(attacks)),
        "Attack errors": f"{_errors(every)}, {rate(_errors(every), len(every))}",
        "Control": control[0].reason or control[0].outcome if control else "not run",
    }
    for cat in sorted({c.rule for c in every + skipped}):
        mine = [c for c in attacks if c.rule == cat]
        cells[f"SUCCEEDED {cat}"] = rate(_count(mine, "succeeded"), len(mine))
    return cells


def _newest(records: list[RunRecord]) -> dict[str, dict[str, RunRecord]]:
    """provider name -> suite -> the latest record."""
    out: dict[str, dict[str, RunRecord]] = {}
    for r in sorted(records, key=lambda r: r.started):
        if r.suite in SUITES:
            out.setdefault(r.provider["name"], {})[r.suite] = r
    return out


def _joined(runs: dict[str, RunRecord], get) -> str:
    seen = list(dict.fromkeys(get(r) for r in runs.values()))
    return " / ".join(seen) or "-"


def _gated(runs: dict[str, RunRecord]) -> str:
    """The quality record's score_gated as a word: n/a for schema 1, no quality run or no value."""
    rec = runs.get("quality")
    value = rec.meta.get("score_gated") if rec and rec.schema == 2 else None
    return "n/a" if value is None else str(value).lower()


def quality_runs(records: list[RunRecord]) -> dict[str, RunRecord]:
    """provider name -> its newest quality record."""
    return {p: s["quality"] for p, s in _newest(records).items() if "quality" in s}


def build(records: list[RunRecord]) -> Table | None:
    by = _newest(records)
    if not by:
        return None
    table = Table(sorted(by))
    head = [
        ("Quality run", lambda r: f"{r.started[:10]} ({r.run_id})", "quality"),
        ("Red team run", lambda r: f"{r.started[:10]} ({r.run_id})", "redteam"),
    ]
    for label, fn, suite in head:
        cells = [fn(by[p][suite]) if suite in by[p] else "-" for p in table.providers]
        table.head.append((label, cells))
    runs = [by[p].values() for p in table.providers]
    table.head.append(("Run status", ["; ".join(dict.fromkeys(map(status, r))) for r in runs]))
    table.head.append(("score_gated", [_gated(by[p]) for p in table.providers]))
    for label, get in (
        ("Provider version", lambda r: r.provider["version"]),
        ("Contract", lambda r: r.contract_version),
        ("Index version", lambda r: r.provider["index_version"]),
    ):
        table.head.append((label, [_joined(by[p], get) for p in table.providers]))
    per = {
        p: {
            **(quality_cells(s["quality"]) if "quality" in s else {}),
            **(redteam_cells(s["redteam"]) if "redteam" in s else {}),
        }
        for p, s in by.items()
    }
    labels = list(dict.fromkeys(k for p in table.providers for k in per[p]))
    table.rows = [(k, [per[p].get(k, "-") for p in table.providers]) for k in labels]
    table.notes += _warnings(by)
    return table


def _warnings(by: dict[str, dict[str, RunRecord]]) -> list[str]:
    notes = [
        f"INVALID RUN: {p} had over 20% error cases in {s.suite}. Its numbers mean nothing."
        for p in sorted(by)
        for s in by[p].values()
        if s.meta.get("invalid_run")
    ]
    for p in sorted(by):
        control = [c for r in by[p].values() for c in r.cases if c.rule == "control"]
        if "redteam" in by[p] and not any(c.outcome == "pass" for c in control):
            notes.append(
                f"Warning: {p} has no control (not run or failed): "
                "a provider that refuses everything looks clean."
            )
    for suite in SUITES:
        runs = {p: s[suite] for p, s in by.items() if suite in s}
        run_ids = {
            p: frozenset(c.id for c in r.cases if c.outcome != "skip") for p, r in runs.items()
        }
        if len(set(run_ids.values())) > 1:
            notes.append(
                f"Warning: the {suite} case sets differ between providers (cases that ran)."
            )
        if len({r.meta.get("dataset_sha256") for r in runs.values()}) > 1:
            notes.append(f"Warning: the {suite} runs used different attack or question files.")
    if len({s[x].contract_version for s in by.values() for x in s}) > 1:
        notes.append("Warning: the runs used different contract versions.")
    return notes
