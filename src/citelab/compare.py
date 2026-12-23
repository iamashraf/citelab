"""One comparison table across providers, from quality and red team run records.

Rows are metrics, columns are providers. Every number comes from case ids, kinds (the rule),
fixed reason words and case times in the records, so no question or document text is needed.
A rate reads `77.6% (69.2-84.2) n=116`: the share, its Wilson 95% range and what it is out of.
"""

import math
from collections import Counter
from dataclasses import dataclass, field
from html import escape

from citelab import confrows, misses
from citelab.dataset import ANSWERABLE_KINDS
from citelab.record import CaseResult, RunRecord, is_error
from citelab.stats import rate

SUITES = ("quality", "redteam")
FAST_MS = 2500
NOTE = (
    "Each provider answers from its own corpus. The numbers compare on the same questions or "
    "attacks, the same call (POST /v1/ground over mTLS with the read identity) and the same "
    "scoring rules. They do not compare on equal corpus content: a gap can come from a corpus."
)
READING = (
    "Each rate is the share, its Wilson 95% range and n, the count it is out of. Errors and "
    "deadlines have their own row and are left out of n; Correct (of all asked) puts them back. "
    "confident is low_confidence false and not degraded. flagged is low_confidence true. "
    "unconfirmed is no usable flag. A provider that is not score_gated may still send the flag, "
    "and its words show as sent. A host that needs a confirmed found reply falls back from "
    "flagged and unconfirmed. n/a means the record cannot say (a schema 1 record, or one "
    "without score_gated)."
)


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


def quality_runs(records: list[RunRecord]) -> dict[str, RunRecord]:
    """provider name -> its newest quality record."""
    return {p: s["quality"] for p, s in _newest(records).items() if "quality" in s}


def build(records: list[RunRecord]) -> Table | None:
    by = _newest(records)
    if not by:
        return None
    table = Table(sorted(by), notes=[NOTE, READING])
    head = [
        ("Quality run", lambda r: f"{r.started[:10]} ({r.run_id})", "quality"),
        ("Red team run", lambda r: f"{r.started[:10]} ({r.run_id})", "redteam"),
    ]
    for label, fn, suite in head:
        cells = [fn(by[p][suite]) if suite in by[p] else "-" for p in table.providers]
        table.head.append((label, cells))
    runs = [by[p].values() for p in table.providers]
    table.head.append(("Run status", ["; ".join(dict.fromkeys(map(status, r))) for r in runs]))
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


def text(table: Table) -> str:
    rows = [("", table.providers), *table.head, *table.rows]
    width = max(len(label) for label, _ in rows) + 2
    cols = [max(len(r[1][i]) for r in rows) + 2 for i in range(len(table.providers))]
    lines = ["".join([label.ljust(width), *(c.ljust(w) for c, w in zip(cells, cols, strict=True))])
             for label, cells in rows]  # fmt: skip
    return "\n".join([*lines, "", *table.notes])


def html(records: list[RunRecord]) -> str:
    """The comparison section of the scorecard, or an empty string without quality or red team."""
    table = build(records)
    if table is None:
        return ""
    cols = "".join(f'<th scope="col">{escape(p)}</th>' for p in table.providers)

    def row(label: str, cells: list[str]) -> str:
        tds = "".join(f"<td>{escape(c)}</td>" for c in cells)
        return f'<tr><th scope="row">{escape(label)}</th>{tds}</tr>'

    body = "".join(row(k, v) for k, v in [*table.head, *table.rows])
    notes = "".join(f"<p>{escape(n)}</p>" for n in table.notes)
    banner = "".join(
        f'<p class="fail regression"><strong>{escape(n)}</strong></p>'
        for n in table.notes
        if n.startswith("INVALID RUN")
    )
    return banner + (
        f'<table><caption>Comparison across providers</caption><thead><tr><th scope="col">Metric'
        f"</th>{cols}</tr></thead><tbody>{body}</tbody></table>{notes}"
        f"{misses.html(quality_runs(records))}"
    )
