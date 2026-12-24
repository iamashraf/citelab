"""Sizing one evidence text to a budget (contract 0.5, V1, V2): whole sentences around the match."""

import re

from citelab.fake.search import tokens

CHARS_PER_TOKEN = 4
UNIT = re.compile(r"\S[^.!?\n]*[.!?]*")  # a sentence, or a title or paragraph line without a stop


def fit(text: str, query: str, room: int, first: bool) -> tuple[str, bool, bool] | None:
    """(text, evidence_truncated, exceeds_budget) for at most room characters, or None when a later
    item has no room. The first item is never empty: its matching sentence is returned whole."""
    if len(text) <= room:
        return text, False, False
    units = [m.span() for m in UNIT.finditer(text)]
    want = tokens(query)
    best = max(range(len(units)), key=lambda i: (len(want & tokens(text[slice(*units[i])])), -i))
    lo = hi = best
    if units[best][1] - units[best][0] > room:
        return (text[slice(*units[best])], True, True) if first else None
    while True:
        if hi + 1 < len(units) and units[hi + 1][1] - units[lo][0] <= room:
            hi += 1
        elif lo > 0 and units[hi][1] - units[lo - 1][0] <= room:
            lo -= 1
        else:
            return text[units[lo][0] : units[hi][1]], True, False
