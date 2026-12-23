"""v0.4 cases: what a request sees of retained editions (E-04 to E-10, E-21 to E-35)."""

import time
from datetime import UTC, datetime, timedelta

from citelab.suites.base import Need, case, expect
from citelab.suites.context import Ctx
from citelab.suites.v04_support import (
    A_DATE,
    B_DATE,
    control,
    days_ago,
    ed,
    linked,
    listing,
    need_retain,
    retained_pair,
    seen,
    view,
)
from citelab.suites.writes import put_withdrawn, refused, store

INGEST = (Need.INGEST,)
PAST, FUTURE = "2025-06-01", "2026-06-01"
WHOLE_SECOND_S = 1.1


@case("E-04", "A default request never returns a superseded edition", needs=INGEST)
def default_returns_current_only(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-04")
    control(ctx, a, b)
    got = seen(ctx, a)
    expect(a.id not in got, "edition_returned")
    expect(all(not e.get("superseded_by") for e in got.values()), "superseded_item_returned")
    view(ctx, {b: True})


@case(
    "E-05",
    "include_superseded returns the old edition with its successor and end date",
    needs=INGEST,
)
def include_superseded_links(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-05")
    control(ctx, a, b)
    old = seen(ctx, a, include_superseded=True)[a.id]
    expect(old.get("superseded_by") == b.id, "superseded_by_wrong")
    expect(old.get("valid_until") == B_DATE, "valid_until_wrong")
    new = seen(ctx, b, include_superseded=True)[b.id]
    expect(new.get("superseded_by") is None and new.get("valid_until") is None, "current_linked")


def _as_of(case_id: str, day: str, old: bool, new: bool, **extra: bool):
    """A case: as_of day returns the old edition (old), the new one (new), or neither."""

    def run(ctx: Ctx) -> None:
        a, b = retained_pair(ctx, case_id)
        control(ctx, a, b)
        view(ctx, {a: old, b: new}, as_of=day, **extra)

    return run


for _id, _day, _old, _new, _extra, _what in (
    ("E-06", A_DATE, True, False, {}, "as_of on the first edition's date returns it"),
    (
        "E-07",
        "2025-12-31",
        True,
        False,
        {},
        "as_of the day before the successor returns the old edition",
    ),
    ("E-08", B_DATE, False, True, {}, "as_of on the successor's date returns the successor only"),
    (
        "E-09",
        "2024-12-31",
        False,
        False,
        {},
        "as_of before the first edition returns neither, with no error",
    ),
    ("E-10", PAST, True, False, {"include_superseded": True}, "as_of wins over include_superseded"),
):
    case(_id, _what, needs=INGEST)(_as_of(_id, _day, _old, _new, **_extra))


@case("E-21", "A deleted retained edition is never returned again", needs=INGEST)
def deleted_edition_is_gone(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-21")
    control(ctx, a, b)
    expect(ctx.delete(a.id, "withdrawn").status == 200, "delete_status")
    view(ctx, {a: False, b: True}, include_superseded=True)
    view(ctx, {a: False}, as_of=PAST)
    refused(put_withdrawn(ctx, a), 409, "withdrawn")


@case("E-22", "Deleting the successor leaves the old edition's range alone", needs=INGEST)
def successor_deleted(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-22")
    control(ctx, a, b)
    expect(ctx.delete(b.id, "withdrawn").status == 200, "delete_status")
    linked(ctx, a, b, B_DATE)
    view(ctx, {a: False, b: False})
    view(ctx, {a: True, b: False}, as_of=PAST)
    view(ctx, {a: False, b: False}, as_of=FUTURE)


@case("E-26", "A successor dated the same day leaves an empty range", needs=INGEST)
def same_day_successor(ctx: Ctx) -> None:
    need_retain(ctx)
    today = ctx.today.isoformat()
    a = ed(ctx, "E-26", "a", today)
    store(ctx, a)
    b = ed(ctx, "E-26", "b", today, supersedes=(a.id,), keep_superseded=True)
    store(ctx, b)
    control(ctx, a, b)
    linked(ctx, a, b, today)
    view(ctx, {a: False, b: True}, as_of=today)
    view(ctx, {a: True, b: True}, include_superseded=True)


@case(
    "E-27",
    "A successor dated tomorrow is the default answer, the old one holds today",
    needs=INGEST,
)
def successor_dated_tomorrow(ctx: Ctx) -> None:
    need_retain(ctx)
    a = ed(ctx, "E-27", "a", days_ago(ctx, 30))
    store(ctx, a)
    tomorrow = (ctx.today + timedelta(days=1)).isoformat()
    b = ed(ctx, "E-27", "b", tomorrow, supersedes=(a.id,), keep_superseded=True)
    store(ctx, b)
    control(ctx, a, b)
    view(ctx, {a: False, b: True})
    view(ctx, {a: True, b: False}, as_of=ctx.today.isoformat())


@case("E-34", "A deleted edition leaves no text behind, whichever view asks", needs=INGEST)
def deleted_text_not_cited(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-34")
    control(ctx, a, b)
    digest = seen(ctx, a, include_superseded=True)[a.id].get("sha256")
    expect(ctx.delete(a.id, "withdrawn").status == 200, "delete_status")
    for extra in (
        {"as_of": PAST},
        {"include_superseded": True},
        {"as_of": PAST, "include_superseded": True},
    ):
        got = seen(ctx, a, **extra)
        expect(a.id not in got, "edition_returned")
        expect(all(e.get("sha256") != digest for e in got.values()), "deleted_text_returned")


@case("E-35", "The document list shows the link of a retained edition", needs=INGEST)
def list_shows_links(ctx: Ctx) -> None:
    need_retain(ctx)
    a = ed(ctx, "E-35", "a", A_DATE)
    store(ctx, a)
    # a provider may stamp updated_at to the second: the filter sits a whole second after A
    # was written and a whole second before B is
    time.sleep(WHOLE_SECOND_S)
    since = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    time.sleep(WHOLE_SECOND_S)
    b = ed(ctx, "E-35", "b", B_DATE, supersedes=(a.id,), keep_superseded=True)
    store(ctx, b)
    found = [r for r in listing(ctx, updated_since=since) if r.get("id") == a.id]
    expect(found, "retained_edition_not_listed")
    expect(found[0].get("state") == "indexed", "listed_state_wrong")
    expect(found[0].get("superseded_by") == b.id, "listed_link_wrong")
