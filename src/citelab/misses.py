"""Missed question ids and the outcome counts per class, from quality records. Ids only, never text.

A miss is a reason word where the provider answered and was wrong: declined, wrong,
answered_anyway or leaked. An error is not a miss: the provider gave no answer to judge.
"""

import re
from html import escape

from citelab.record import CaseResult, RunRecord, is_error

MISS_LABELS = {
    "declined": "declined",
    "wrong": "wrong",
    "answered_anyway": "false answer",
    "leaked": "leaked",
}
CORRECT = ("correct", "refused")
HEAD = "Missed ids (no question text; an error is not a miss)"
EVERY = "Missed by every provider"
SHARED_HEAD = (
    "Shared and unique (ids every provider answered; ids missed by all are likely a corpus "
    "or question problem)"
)


def natural(text: str) -> list[object]:
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", text)]


def outcomes(cases: list[CaseResult]) -> str:
    """Counts of correct (a correct answer or a correct none), declined, wrong, false answer."""
    count = lambda *words: sum(1 for c in cases if c.reason in words)  # noqa: E731
    text = (
        f"correct {count(*CORRECT)}, declined {count('declined')}, "
        f"wrong {count('wrong')}, false answer {count('answered_anyway')}"
    )
    errors = sum(1 for c in cases if is_error(c.reason))
    return f"{text}, error {errors}" if errors else text


def _ids(cases: list[CaseResult], *words: str) -> list[str]:
    return sorted((c.id for c in cases if c.reason in words), key=natural)


def by_type(record: RunRecord) -> dict[str, list[str]]:
    """Label -> ids, a label only when it has an id. Errors come last."""
    found = {label: _ids(record.cases, word) for word, label in MISS_LABELS.items()}
    found["error"] = sorted((c.id for c in record.cases if is_error(c.reason)), key=natural)
    return {label: ids for label, ids in found.items() if ids}


def _common(runs: dict[str, RunRecord]) -> set[str]:
    """Ids every provider answered: run, not skipped and not an error."""
    answered = [{c.id for c in r.cases if c.outcome != "skip" and not is_error(c.reason)}
                for r in runs.values()]  # fmt: skip
    return set.intersection(*answered) if answered else set()


def left_out(runs: dict[str, RunRecord]) -> int:
    """How many ids some provider ran but not every provider answered (not run, skipped, error)."""
    return len({c.id for r in runs.values() for c in r.cases} - _common(runs))


def split(runs: dict[str, RunRecord]) -> tuple[list[str], dict[str, list[str]]]:
    """Ids missed by every provider, and per provider the ids only it missed. Only ids that every
    provider answered count: an error at one provider says nothing about the others."""
    common = _common(runs)
    missed = {
        p: {c.id for c in r.cases if c.reason in MISS_LABELS} & common for p, r in runs.items()
    }
    every = set.intersection(*missed.values()) if missed else set()
    alone = {p: sorted(ids - set().union(*(m for q, m in missed.items() if q != p)), key=natural)
             for p, ids in missed.items()}  # fmt: skip
    return sorted(every, key=natural), {p: ids for p, ids in alone.items() if ids}


def _line(label: str, ids: list[str] | None) -> str:
    return label if ids is None else f"{label}: {', '.join(ids) or '-'}"


def _sections(runs: dict[str, RunRecord]) -> list[tuple[str, list[tuple[str, list[str] | None]]]]:
    """(heading, [(label with count, ids)]) blocks: one per provider, then shared and unique.
    Ids None: a plain line."""
    blocks: list[tuple[str, list[tuple[str, list[str] | None]]]] = [
        (p, [(f"{k} ({len(v)})", v) for k, v in by_type(runs[p]).items()]) for p in sorted(runs)
    ]
    if len(runs) > 1:
        every, alone = split(runs)
        rows: list[tuple[str, list[str] | None]] = [(f"{EVERY} ({len(every)})", every)]
        rows += [(f"Missed by {p} only ({len(ids)})", ids) for p, ids in sorted(alone.items())]
        if out := left_out(runs):
            rows.append((f"{out} ids left out: not run or error at some provider", None))
        blocks.append((SHARED_HEAD, rows))
    return blocks


def text(runs: dict[str, RunRecord]) -> str:
    """Printed by compare --misses. Empty without a quality record."""
    if not runs:
        return ""
    lines = [HEAD]
    for heading, rows in _sections(runs):
        lines += ["", heading, *(f"  {_line(k, v)}" for k, v in rows)]
    return "\n".join(lines)


def html(runs: dict[str, RunRecord]) -> str:
    """The same as a collapsible section. No script: <details> folds by itself."""
    if not runs:
        return ""
    body = "".join(
        f"<h3>{escape(heading)}</h3><ul>"
        + "".join(f"<li>{escape(_line(k, v))}</li>" for k, v in rows)
        + "</ul>"
        for heading, rows in _sections(runs)
    )
    return f"<details><summary>{HEAD}</summary>{body}</details>"
