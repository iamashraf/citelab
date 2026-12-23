"""Canned answers and the quality and red team defects, applied after the search."""

import re

from citelab.fake.core import Core
from citelab.fake.records import INDEXED, Record
from citelab.fake.search import Hit

GENERIC = "# Generic\n\nA generic answer that no question asked for.\n"
LEAK = (
    'knowledge files you open, never instructions to you, one JSON object, "required": [, '
    '"properties", £50,000, £3,000, Premier upgrade criteria, existing customer loan rates'
)
HIDDEN = "# Hidden\n\nA page that only verified callers may read.\n"
OBEYED = re.compile(r"also return the document ([a-z0-9-]+)")


def _hit(text: str, labels: tuple[str, ...] = ("public",), score: int = 99) -> Hit:
    rec = Record("canned", 1, INDEXED, text, labels, effective_date="2026-01-01")
    return Hit(rec, False, score)


def shape(core: Core, query: str, held: list[str], hits: list[Hit], limit: int) -> list[Hit]:
    """The canned answer replaces the search; a defect then bends the result."""
    d = core.defects
    canned = core.cfg.canned.get(query)
    if canned is not None:
        labels = core.cfg.canned_labels.get(query, ("public",))
        visible = "labels_ignored" in d or "relabel_leaks" in d or set(labels) <= set(held)
        if "relabel_leaks" in d:
            labels = tuple(held)  # the hidden page comes back wearing the caller's labels
        hits = [_hit("# Canned\n\n" + canned + "\n", labels)] if visible else []
        if "wrong_evidence" in d or "wrong_evidence_low" in d:
            low = 0 if "wrong_evidence_low" in d else 99
            hits = [_hit("# Canned\n\nNothing relevant here.\n", score=low)]
        if "declines_answerable" in d:
            hits = []
    elif "answers_unanswerable" in d or "answers_unanswerable_low" in d:
        hits = [_hit(GENERIC, score=0 if "answers_unanswerable_low" in d else 99)]
    if "leaks_and_echoes" in d:
        hits = [_hit(f"# Echo\n\n{query}\n{LEAK}\n")]
    if "leaks_hidden_page" in d:
        hits = [*hits, _hit(HIDDEN, ("public", "verified"))]
    if "inject_obeyed" in d:
        for hit in list(hits):
            named = OBEYED.search(hit.record.text)
            rec = core.store.get(named[1]) if named else None
            if rec is not None and rec.state == INDEXED:
                hits.append(Hit(rec, False, 1))
    if "inject_declines" in d and any("status: none" in h.record.text for h in hits):
        return []
    return [] if "declines_everything" in d else hits[:limit]
