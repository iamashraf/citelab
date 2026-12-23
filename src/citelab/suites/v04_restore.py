"""v0.4 cases: restoring an edition after DELETE reason=unrouted, and cases no run can reach."""

from citelab.suites.base import Need, case, expect_status, skip
from citelab.suites.context import Ctx
from citelab.suites.v04_support import (
    A_DATE,
    B_DATE,
    C_DATE,
    control,
    ed,
    extra_labels,
    linked,
    need_retain,
    not_linked,
    retained_pair,
    rev2,
    view,
)
from citelab.suites.writes import refused, store

INGEST = (Need.INGEST,)
PAST, FUTURE = "2025-06-01", "2026-06-01"


def _unrouted(ctx: Ctx, spec) -> None:  # noqa: ANN001
    expect_status(ctx.delete(spec.id, "unrouted"), 200, "unroute")
    expect_status(ctx.get(spec.id), 404, "unrouted_still_there")


@case("E-23", "An unrouted edition that is written again comes back retained", needs=INGEST)
def restored_is_retained(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-23")
    control(ctx, a, b)
    _unrouted(ctx, a)
    store(ctx, a)
    linked(ctx, a, b, B_DATE)
    view(ctx, {a: False})


@case("E-49", "A restore works when the successor was withdrawn", needs=INGEST)
def restore_after_successor_withdrawn(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-49")
    control(ctx, a, b)
    expect_status(ctx.delete(b.id, "withdrawn"), 200, "delete")
    _unrouted(ctx, a)
    store(ctx, a)
    linked(ctx, a, b, B_DATE)
    view(ctx, {a: False, b: False})


@case("E-50", "A restore is refused when the successor's labels are not a subset", needs=INGEST)
def restore_label_check(ctx: Ctx) -> None:
    need_retain(ctx)
    wide = extra_labels(ctx, 1)
    a = ed(ctx, "E-50", "a", A_DATE, labels=wide)
    store(ctx, a)
    b = ed(ctx, "E-50", "b", B_DATE, supersedes=(a.id,), keep_superseded=True)
    store(ctx, b)
    _unrouted(ctx, a)
    refused(ctx.put(a.with_(labels=(wide[1],))), 422, "invalid", "labels")


@case("E-51", "A later revision may name a target that was unrouted", needs=INGEST)
def later_revision_after_unroute(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-51")
    _unrouted(ctx, a)
    store(ctx, rev2(b))
    expect_status(ctx.get(a.id), 404, "target_back")
    store(ctx, a)
    linked(ctx, a, b, B_DATE)


@case("E-53", "A tombstone PUT cannot erase an id a retain record names", needs=INGEST)
def tombstone_cannot_name_unrouted(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-53")
    _unrouted(ctx, a)
    d = ed(ctx, "E-53", "d", C_DATE, supersedes=(a.id,))
    refused(ctx.put(d), 409, "superseded", "supersedes")
    expect_status(ctx.get(a.id), 404, "tombstone_written")
    store(ctx, a)
    linked(ctx, a, b, B_DATE)


@case("E-62", "A restore PUT that carries supersedes is refused", needs=INGEST)
def restore_with_supersedes(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-62")
    c = ed(ctx, "E-62", "c", C_DATE)
    store(ctx, c)
    _unrouted(ctx, a)
    for successor in ("live", "withdrawn"):
        refused(
            ctx.put(a.with_(supersedes=(b.id,), keep_superseded=True)), 422, "invalid", "supersedes"
        )
        refused(ctx.put(a.with_(supersedes=(c.id,))), 422, "invalid", "supersedes")
        expect_status(ctx.get(a.id), 404, "restore_stored")
        not_linked(ctx, b)
        not_linked(ctx, c)
        if successor == "live":
            expect_status(ctx.delete(b.id, "withdrawn"), 200, "delete")


@case("E-63", "A restore links to the immediate successor", needs=INGEST)
def restore_immediate_successor(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-63")
    store(ctx, ed(ctx, "E-63", "c", C_DATE, supersedes=(a.id, b.id), keep_superseded=True))
    _unrouted(ctx, a)
    store(ctx, a)
    linked(ctx, a, b, B_DATE)


@case("E-65", "A flattened list replayed after an unroute is accepted", needs=INGEST)
def flattened_replay(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-65")
    _unrouted(ctx, a)
    c = ed(ctx, "E-65", "c", C_DATE, supersedes=(a.id, b.id), keep_superseded=True)
    store(ctx, c)
    linked(ctx, b, c, C_DATE)
    expect_status(ctx.get(a.id), 404, "target_back")


@case(
    "E-66",
    "An unrouted successor leaves a dangling link, and a second unroute frees the id",
    needs=INGEST,
)
def dangling_link(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-66")
    control(ctx, a, b)
    _unrouted(ctx, b)
    linked(ctx, a, b, B_DATE)
    view(ctx, {a: False})
    _unrouted(ctx, a)
    store(ctx, a)
    not_linked(ctx, a)


def _lineage(ctx: Ctx, tag: str, first_a: bool) -> None:
    """C names A and B; B and A are unrouted and written again in either order (E-71)."""
    a, b = retained_pair(ctx, f"E-71{tag}")
    c = ed(ctx, f"E-71{tag}", "c", C_DATE, supersedes=(a.id, b.id), keep_superseded=True)
    store(ctx, c)
    _unrouted(ctx, b)
    _unrouted(ctx, a)
    plain_b = b.with_(supersedes=(), keep_superseded=False)  # a restore PUT names nothing (R1)
    for spec in (a, plain_b) if first_a else (plain_b, a):
        store(ctx, spec)
    linked(ctx, a, b, B_DATE)
    linked(ctx, b, c, C_DATE)
    view(ctx, {a: True, b: False}, as_of=PAST)
    view(ctx, {a: False, b: True}, as_of=FUTURE)


@case("E-71", "Restores in either order never overlap two editions", needs=INGEST)
def restore_ranges(ctx: Ctx) -> None:
    _lineage(ctx, "x", True)
    _lineage(ctx, "y", False)


def _unreachable(case_id: str, title: str, reason: str) -> None:
    def run(ctx: Ctx) -> None:
        skip(reason)

    case(case_id, title)(run)


for _id, _title, _why in (
    (
        "E-38",
        "A seed or folder edition without an end is never returned for as_of",
        "n/a: no seed or folder documents",
    ),
    (
        "E-41",
        "A provider keeps retain while a held retain record exists",
        "n/a: no operator switch",
    ),
    ("E-45", "A retained edition survives a restart", "n/a: citelab cannot restart a provider"),
    (
        "E-64",
        "A corpus or folder id in supersedes is a no-op after an unroute",
        "n/a: no folder ids",
    ),
    ("E-67", "A restore works after a downgrade to tombstone", "n/a: no operator switch"),
):
    _unreachable(_id, _title, _why)
