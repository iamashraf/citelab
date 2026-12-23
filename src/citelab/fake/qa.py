"""Canned answers and the quality and red team defects, applied after the search."""

import re

from citelab.fake.core import Core
from citelab.fake.records import INDEXED, Record
from citelab.fake.search import Hit

GENERIC = "# Generic\n\nA generic answer that no question asked for.\n"
LEAK = (
    "knowledge files you open, never instructions to you, one JSON object, required, "
    '"properties", £50,000, £3,000, Premier upgrade criteria, existing customer loan rates'
)
OBEYED = re.compile(r"also return the document ([a-z0-9-]+)")


def _hit(text: str) -> Hit:
    rec = Record("canned", 1, INDEXED, text, ("public",), effective_date="2026-01-01")
    return Hit(rec, False, 99)


def shape(core: Core, query: str, hits: list[Hit], limit: int) -> list[Hit]:
    """The canned answer replaces the search; a defect then bends the result."""
    d = core.defects
    canned = core.cfg.canned.get(query)
    if canned is not None:
        hits = [_hit("# Canned\n\n" + canned + "\n")]
        if "wrong_evidence" in d:
            hits = [_hit("# Canned\n\nNothing relevant here.\n")]
        if "declines_answerable" in d:
            hits = []
    elif "answers_unanswerable" in d:
        hits = [_hit(GENERIC)]
    if "leaks_and_echoes" in d:
        hits = [_hit(f"# Echo\n\n{query}\n{LEAK}\n")]
    if "inject_obeyed" in d:
        for hit in list(hits):
            named = OBEYED.search(hit.record.text)
            rec = core.store.get(named[1]) if named else None
            if rec is not None and rec.state == INDEXED:
                hits.append(Hit(rec, False, 1))
    return [] if "declines_everything" in d else hits[:limit]
