"""Word-overlap search over the visible documents. Deterministic, no index."""

import re
from dataclasses import dataclass

from citelab.fake.records import Record

MIN_TOKEN = 3
MIN_SHARED = 2


@dataclass(frozen=True)
class Hit:
    record: Record
    ghost: bool
    score: int


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) >= MIN_TOKEN}


def search(
    entries: list[tuple[Record, bool]],
    query: str,
    labels: list[str],
    limit: int,
    d: frozenset[str],
) -> list[Hit]:
    """Visible entries sharing at least two tokens with the query, best first, at most limit.

    A document is visible only when the caller holds ALL its labels (labels_any: ANY of them).
    A document with no labels is visible to nobody.
    """
    held = set(labels)
    wanted = tokens(query)
    hits = []
    for rec, ghost in entries:
        mine = set(rec.labels)
        seen = bool(mine & held) if "labels_any" in d else bool(mine) and mine <= held
        seen = seen or "labels_ignored" in d
        shared = len(wanted & tokens(rec.text)) if seen else 0
        if shared >= MIN_SHARED:
            hits.append(Hit(rec, ghost, shared))
    hits.sort(key=lambda h: (-h.score, h.record.id, h.record.revision))
    return hits[:limit]
