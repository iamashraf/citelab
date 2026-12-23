"""A miss word split by the low_confidence flag, for the compare table."""

from citelab.record import CaseResult
from citelab.stats import rate


def split(
    cases: list[CaseResult], word: str, label: str, total: int, gated: bool | None
) -> dict[str, str]:
    """Rows for one miss word, from the word each case recorded. gated is the record's
    score_gated: None when the record cannot say (schema 1, or no score_gated), then every row is
    n/a. A provider that is not score gated may still send low_confidence (E-69), and E-70 treats
    a sent false as confirmed, so its words are shown as recorded."""
    miss = [c for c in cases if c.reason == word]
    keys = (
        f"{label}, confident (false)",
        f"{label}, flagged (true)",
        f"{label}, unconfirmed (no flag)",
        f"{label}, host falls back (flagged or unconfirmed)",
    )
    if gated is None or not all(c.confidence for c in miss):
        return dict.fromkeys(keys, "n/a")

    def cell(*words: str) -> str:
        return rate(sum(1 for c in miss if c.confidence in words), total)

    return dict(zip(keys, (cell("confident"), cell("flagged"), cell("unconfirmed"),
                           cell("flagged", "unconfirmed")), strict=True))  # fmt: skip
