"""One static HTML page that puts runs side by side. No script, no external resource.

Every value that comes from a record goes through html.escape: provider versions and reasons
are provider-controlled.
"""

import re
from collections.abc import Callable
from html import escape

from citelab import compare
from citelab.gate import Baseline
from citelab.record import CaseResult, RunRecord

CSS = (
    "body{font-family:sans-serif;margin:1.5rem}table{border-collapse:collapse;margin:1rem 0}"
    "th,td{border:1px solid #888;padding:.3rem .6rem;text-align:left}"
    "caption{font-weight:bold;text-align:left;padding:.3rem 0}"
    ".pass{background:#cfe8cf}.fail{background:#f4c7c3}.skip{background:#ddd}"
    ".none{color:#555}.regression{font-weight:bold;border:3px double #900}"
)

SUMMARY_ROWS: list[tuple[str, Callable[[RunRecord], str]]] = [
    ("Provider version", lambda r: escape(r.provider["version"])),
    ("Index version", lambda r: escape(r.provider["index_version"])),
    ("Contract version", lambda r: escape(r.contract_version)),
    ("Suite", lambda r: escape(r.suite)),
    ("Run id", lambda r: escape(r.run_id)),
    ("Pass", lambda r: str(r.summary["pass"])),
    ("Fail", lambda r: str(r.summary["fail"])),
    ("Skip", lambda r: str(r.summary["skip"])),
    ("Pass rate", lambda r: _rate(r)),
    ("Started", lambda r: escape(r.started)),
]


def _natural(text: str) -> list[object]:
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", text)]


def _labels(records: list[RunRecord]) -> list[str]:
    names = [r.provider["name"] for r in records]
    return [
        f"{n} ({r.run_id})" if names.count(n) > 1 else n
        for n, r in zip(names, records, strict=True)
    ]


def _regressed(record: RunRecord, baselines: dict[str, Baseline]) -> set[str]:
    baseline = baselines.get(record.provider["name"])
    if baseline is None:
        return set()
    return set(baseline.passing) - {c.id for c in record.cases if c.outcome == "pass"}


def _rate(record: RunRecord) -> str:
    total = len(record.cases)
    return f"{100 * record.summary['pass'] / total:.1f}%" if total else "n/a"


def _head(first: str, labels: list[str]) -> str:
    cols = "".join(f'<th scope="col">{escape(label)}</th>' for label in labels)
    return f'<thead><tr><th scope="col">{first}</th>{cols}</tr></thead>'


def _summary(
    records: list[RunRecord], labels: list[str], regressed: list[set[str]], on: bool
) -> str:
    rows = [(name, [fn(r) for r in records]) for name, fn in SUMMARY_ROWS]
    if on:
        rows.append(("Regressions", [str(len(reg)) for reg in regressed]))
    body = "".join(
        f'<tr><th scope="row">{name}</th>{"".join(f"<td>{c}</td>" for c in cells)}</tr>'
        for name, cells in rows
    )
    return (
        f"<table><caption>Summary</caption>{_head('Metric', labels)}<tbody>{body}</tbody></table>"
    )


def _cell(result: CaseResult | None, regression: bool) -> str:
    mark = " REGRESSION" if regression else ""
    css = " regression" if regression else ""
    if result is None:
        return f'<td class="none{css}" title="not in this run">-{mark}</td>'
    title = escape(result.reason)
    return f'<td class="{result.outcome}{css}" title="{title}">{escape(result.outcome)}{mark}</td>'


def _cases(records: list[RunRecord], labels: list[str], regressed: list[set[str]]) -> str:
    first: dict[str, CaseResult] = {}
    for record in records:
        for c in record.cases:
            first.setdefault(c.id, c)
    by_run = [{c.id: c for c in r.cases} for r in records]
    lost = set().union(*regressed)  # a case missing from every run still needs its row
    rows = []
    for case_id in sorted(first.keys() | lost, key=_natural):
        rule = first[case_id].rule if case_id in first else case_id.split(".")[0]
        cells = "".join(
            _cell(by_run[i].get(case_id), case_id in regressed[i]) for i in range(len(records))
        )
        rows.append(
            f'<tr><th scope="row">{escape(case_id)}</th><td>{escape(rule)}</td>{cells}</tr>'
        )
    head = _head("Case", ["Rule", *labels])
    return f"<table><caption>Cases</caption>{head}<tbody>{''.join(rows)}</tbody></table>"


def render(records: list[RunRecord], baselines: dict[str, Baseline] | None = None) -> str:
    if not records:
        raise ValueError("a scorecard needs at least one record")
    baselines = baselines or {}
    labels = _labels(records)
    regressed = [_regressed(r, baselines) for r in records]
    on = any(r.provider["name"] in baselines for r in records)
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>citelab scorecard</title><style>{CSS}</style></head>"
        f"<body><h1>citelab scorecard</h1>{compare.html(records)}"
        f"{_summary(records, labels, regressed, on)}"
        f"{_cases(records, labels, regressed)}</body></html>\n"
    )
