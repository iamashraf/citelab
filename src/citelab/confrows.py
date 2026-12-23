"""A miss word split by the low_confidence flag, for the compare table."""

from citelab.record import CaseResult
from citelab.stats import rate

NOT_GATED = "n/a: not score_gated"


def split(
    cases: list[CaseResult], word: str, label: str, total: int, gated: bool | None
) -> dict[str, str]:
    """Rows for one miss word. gated is the record's score_gated: None when the record cannot say
    (schema 1, or no score_gated), then every row is n/a. A provider that is not score gated sends
    no usable flag: its misses are neither confident nor flagged, so they are all unconfirmed.
    flagged is only what the provider said (true). unconfirmed is what it did not say."""
    miss = [c for c in cases if c.reason == word]
    keys = (
        f"{label}, confident (false)",
        f"{label}, flagged (true)",
        f"{label}, unconfirmed (no flag)",
        f"{label}, host falls back (flagged or unconfirmed)",
    )
    if gated is None or (gated and not all(c.confidence for c in miss)):
        return dict.fromkeys(keys, "n/a")

    def cell(*words: str) -> str:
        return rate(sum(1 for c in miss if c.confidence in words), total)

    if not gated:
        return {
            keys[0]: NOT_GATED,
            keys[1]: NOT_GATED,
            keys[2]: rate(len(miss), total),
            keys[3]: rate(len(miss), total),
        }
    return dict(zip(keys, (cell("confident"), cell("flagged"), cell("unconfirmed"),
                           cell("flagged", "unconfirmed")), strict=True))  # fmt: skip
