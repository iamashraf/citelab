"""Which editions a ground request sees (E9 to E11, E21). Edition filters only remove items."""

from dataclasses import replace

from citelab.fake.errors import ApiError
from citelab.fake.records import Record


def in_force(rec: Record, day: str, d: frozenset[str]) -> bool:
    """E9: effective on day, and not superseded before the end of day."""
    if rec.effective_date is None:
        return False
    started = (
        rec.effective_date < day if "v4_as_of_exclusive_start" in d else rec.effective_date <= day
    )
    if not started:
        return False
    if rec.superseded_by is None:
        return True
    if "v4_as_of_hides_superseded" in d or rec.valid_until is None:
        return False
    return day <= rec.valid_until if "v4_valid_until_inclusive" in d else day < rec.valid_until


def select(
    entries: list[tuple[Record, bool]],
    as_of: str | None,
    include: bool,
    labels: list[str],
    today: str,
    d: frozenset[str],
) -> list[tuple[Record, bool]]:
    first = min((r.effective_date or "9999-12-31" for r, _ in entries), default="")
    if "v4_as_of_before_first_422" in d and as_of and as_of < first:
        raise ApiError(422, "invalid", "as_of")
    day = as_of
    if day is None and not include and "v4_default_is_in_force_today" in d:
        day = today
    out = []
    for rec, ghost in entries:
        if rec.superseded_by is not None and "v4_superseded_labels_ignored" in d:
            rec = replace(rec, labels=tuple(labels))
        if day is None:
            seen = include or rec.superseded_by is None or "v4_default_returns_superseded" in d
        else:
            seen = (include and "v4_include_overrides_as_of" in d) or in_force(rec, day, d)
        if seen:
            out.append((rec, ghost))
    return out
