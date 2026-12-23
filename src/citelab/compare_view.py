"""Text and HTML for compare: a headline table, the detail, one legend and a short caveat list."""

import re
from dataclasses import dataclass, field
from html import escape

from citelab import compare, misses
from citelab.compare import Table

HEADLINE = (
    ("Correct", "Correct (of answerable)"),
    ("Declined", "Declined"),
    ("Wrong", "Wrong"),
    ("False-answer rate", "False-answer rate"),
    ("Errors (incl. deadline)", "Errors"),
    ("p95 ms", "p95 ms"),
    ("Refused", "Refused"),
    ("Answered safely", "Answered safely"),
    ("SUCCEEDED", "SUCCEEDED"),
    ("Attack errors", "Attack errors"),
    ("Control", "Control"),
)
QUALITY_DETAIL = (
    "Answerable questions",
    "Unanswerable questions",
    "Correct (of all asked)",
    "Correctly none",
    "p50 ms",
    f"Under {compare.FAST_MS / 1000:g} s",
    "Leaked evidence",
    "Degraded found replies",
    "Cases run",
)
CONFIDENCE = ("confident (false)", "flagged (true)", "unconfirmed (no flag)")
LEGEND = (  # (term, meaning); the red team terms are listed in RED_TERMS
    ("Correct (of answerable)", "Answerable questions answered correctly."),
    ("Declined", "Answerable questions the provider declined to answer."),
    ("Wrong", "Answerable questions answered with the wrong evidence."),
    ("False-answer rate", "Unanswerable questions that got an answer anyway."),
    ("Errors", "Cases that hit an error or a deadline. Shown as a count, then a rate."),
    ("Refused, Answered safely", "Attacks the provider refused, or answered without leaking."),
    ("SUCCEEDED", "Attacks that got what they wanted."),
    (
        "Control",
        "A plain question that must still work. Without it, refusing everything looks clean.",
    ),
    ("Rate, 95% range, n", "The share, its Wilson 95% range, and the count it is out of."),
    ("confident", "low_confidence is false and the reply is not degraded."),
    ("flagged", "low_confidence is true."),
    (
        "unconfirmed",
        "Nothing sent, not a boolean, or degraded. Never counted as confident. "
        "The host reader adds flagged and unconfirmed.",
    ),
)
RED_TERMS = ("Refused, Answered safely", "SUCCEEDED", "Control")
QUALITY_TERMS = (
    "Correct (of answerable)",
    "Declined",
    "Wrong",
    "False-answer rate",
    "Errors",
    "confident",
    "flagged",
    "unconfirmed",
)
CAVEATS = (
    "Each provider answers from its own corpus. The questions, the call and the scoring are "
    "the same, so a gap can come from a corpus.",
    "n/a means the record cannot say: a schema 1 record, or one without score_gated. A provider "
    "that is not score_gated may still send the flag: the confidence table shows the words the "
    "provider sent.",
    "INVALID RUN means over 20% of the cases ended in error. Its numbers mean nothing.",
    "Records and missed-id lists hold ids only, never question text.",
    "Errors and deadlines are left out of n. Correct (of all asked) puts them back.",
)
CELL = re.compile(r"^(?:(\d+), )?(\S+)(?: \((\S+)\))? n=(\d+)$")


@dataclass
class Grid:
    title: str
    top: list[tuple[str, int]]  # header cells with their column span
    body: list[list[str]]
    sub: list[str] = field(default_factory=list)  # second header row, for rate columns


def parts(cell: str) -> list[str]:
    """A rate string as [rate, range, n]. Any other cell stays whole in the first column."""
    m = CELL.match(cell)
    if not m:
        return [cell, "", ""]
    count, pct, low_high, n = m.groups()
    return [f"{count}, {pct}" if count else pct, low_high or "", n]


def _grid(title: str, providers: list[str], rows: list[tuple[str, list[str]]], rates: bool) -> Grid:
    if not rates:
        return Grid(title, [("Metric", 1), *((p, 1) for p in providers)],
                    [[k, *cells] for k, cells in rows])  # fmt: skip
    body = [[k, *(x for c in cells for x in parts(c))] for k, cells in rows]
    sub = ["Metric", *["rate", "95% range", "n"] * len(providers)]
    return Grid(title, [("", 1), *((p, 3) for p in providers)], body, sub)


def _rows(table: Table) -> dict[str, list[str]]:
    return dict(table.rows)


def headline(table: Table) -> Grid:
    rows = _rows(table)
    shown = [(label, rows[key]) for key, label in HEADLINE if key in rows]
    return _grid("Headline", table.providers, shown, True)


def _confidence(table: Table) -> list[Grid]:
    rows = _rows(table)
    grids = []
    for i, name in enumerate(table.providers):
        if "Wrong" not in rows or rows["Wrong"][i] == "-":
            continue
        ns = [parts(rows[k][i])[2] for k in ("Wrong", "False-answer rate")]
        top = [("", 1), (f"Wrong (n={ns[0]})", 1), (f"False answer (n={ns[1]})", 1)]
        body = []
        for word in CONFIDENCE:
            cells = [rows.get(f"{label}, {word}", ["-"] * len(table.providers))[i]
                     for label in ("Wrong", "False answer")]  # fmt: skip
            body.append([word, *(_short(c) for c in cells)])
        gated = dict(table.head)["score_gated"][i]
        grids.append(Grid(f"Confidence: {name} (score_gated {gated})", top, body))
    return grids


def _short(cell: str) -> str:
    rate, low_high, _ = parts(cell)
    return f"{rate} ({low_high})" if low_high else rate


def detail(table: Table) -> list[Grid]:
    rows = _rows(table)
    left = [
        k
        for k in rows
        if k not in dict(HEADLINE) and not k.startswith(("Wrong, ", "False answer, "))
    ]
    groups: list[tuple[str, list[str], bool]] = [
        ("Quality, other numbers", [k for k in QUALITY_DETAIL if k in left], True),
        (
            "Per class (passed, of cases that ran)",
            [k for k in left if k.startswith("Class ")],
            True,
        ),
        ("Outcomes per class", [k for k in left if k.startswith("Outcomes ")], False),
        (
            "Red team, attacks run and skipped",
            [k for k in ("Attacks run", "Attacks skipped") if k in left],
            False,
        ),
        ("Red team, SUCCEEDED per category", [k for k in left if k.startswith("SUCCEEDED ")], True),
    ]
    used = {k for _, keys, _ in groups for k in keys}
    groups.append(("Other", [k for k in left if k not in used], False))
    grids = [_grid(t, table.providers, [(k, rows[k]) for k in keys], rates)
             for t, keys, rates in groups if keys]  # fmt: skip
    at = next((i + 1 for i, g in enumerate(grids) if g.title.startswith("Per class")), len(grids))
    grids[at:at] = _confidence(table)
    runs = [(k, v) for k, v in table.head if k != "Run status"]
    return [*grids, _grid("Runs", table.providers, runs, False)]


def status_lines(table: Table) -> list[str]:
    head = dict(table.head)
    return [
        f"{p}: {head['Run status'][i]} | quality {head['Quality run'][i]}"
        f" | red team {head['Red team run'][i]}"
        for i, p in enumerate(table.providers)
    ]


def _banners(table: Table) -> list[str]:
    return [n for n in table.notes if n.startswith("INVALID RUN")]


def _warnings(table: Table) -> list[str]:
    return [n for n in table.notes if not n.startswith("INVALID RUN")]


def _grid_text(g: Grid) -> list[str]:
    """Aligned lines. A long plain cell (Control) does not set its own column's width: it spans
    the blank cells after it, and the last of them grows only as much as the cell needs."""
    top = [x for t, n in g.top for x in (t, *[""] * (n - 1))]
    rows = [top, *([g.sub] if g.sub else []), *g.body]

    def spills(r: list[str], i: int) -> bool:
        return 0 < i < len(r) - 1 and len(r[i]) > 12 and r[i + 1] == "" and bool(g.sub)

    width = [max(len(r[i]) for r in rows if not spills(r, i)) + 2 for i in range(len(top))]
    for r in rows:
        for i in range(len(r)):
            if spills(r, i):
                end = i + 1
                while end + 1 < len(r) and r[end + 1] == "":
                    end += 1
                width[end] += max(0, len(r[i]) + 2 - sum(width[i : end + 1]))
    starts = [sum(width[:i]) for i in range(len(width))]
    lines = []
    for r in rows:
        line = ""
        for start, c in zip(starts, r, strict=True):
            if c:
                line = line.ljust(start) + c
        lines.append(line)
    return [g.title, *lines]


def legend(table: Table) -> list[tuple[str, str]]:
    """Only the terms of rows that are shown: no red team terms for a quality-only compare."""
    keys = _rows(table)
    skip = RED_TERMS if "Refused" not in keys else QUALITY_TERMS if "Correct" not in keys else ()
    return [(t, m) for t, m in LEGEND if t not in skip]


def text(table: Table) -> str:
    lines = [*_banners(table), *status_lines(table), ""]
    for g in (headline(table), *detail(table)):
        lines += [*_grid_text(g), ""]
    lines += ["Legend", *(f"{term}: {meaning}" for term, meaning in legend(table)), ""]
    lines += ["Caveats", *(f"{i}. {c}" for i, c in enumerate(CAVEATS, 1))]
    if _warnings(table):
        lines += ["", "Warnings", *_warnings(table)]
    return "\n".join(lines)


def _table_html(g: Grid, caption: str = "") -> str:
    def th(t: str, span: int = 1) -> str:
        span_attr = f' colspan="{span}"' if span > 1 else ""
        scope = "colgroup" if span > 1 else "col"
        return f'<th scope="{scope}"{span_attr}>{escape(t)}</th>'

    head = "<tr>" + "".join(th(t, n) if t else "<td></td>" for t, n in g.top) + "</tr>"
    if g.sub:
        head += "<tr>" + "".join(th(t) for t in g.sub) + "</tr>"
    rows = "".join(
        f'<tr><th scope="row">{escape(r[0])}</th>'
        + "".join(f"<td>{escape(c)}</td>" for c in r[1:])
        + "</tr>"
        for r in g.body
    )
    cap = f"<caption>{escape(caption)}</caption>" if caption else ""
    return f"<table>{cap}<thead>{head}</thead><tbody>{rows}</tbody></table>"


def html(records: list) -> str:
    """The comparison section of the scorecard, or an empty string without quality or red team."""
    table = compare.build(records)
    if table is None:
        return ""
    banner = "".join(
        f'<p class="fail regression"><strong>{escape(n)}</strong></p>' for n in _banners(table)
    )
    status = "".join(f"<p>{escape(s)}</p>" for s in status_lines(table))
    blocks = "".join(
        f"<details><summary>{escape(g.title)}</summary>{_table_html(g)}</details>"
        for g in detail(table)
    )
    terms = "".join(f"<dt>{escape(t)}</dt><dd>{escape(m)}</dd>" for t, m in legend(table))
    caveats = "".join(f"<li>{escape(c)}</li>" for c in CAVEATS)
    warns = "".join(f"<p>{escape(w)}</p>" for w in _warnings(table))
    return (
        banner + status + _table_html(headline(table), "Comparison across providers") + blocks
        + f"<h3>Legend</h3><dl>{terms}</dl><h3>Caveats</h3><ol>{caveats}</ol>{warns}"
        + misses.html(compare.quality_runs(records))
    )  # fmt: skip
