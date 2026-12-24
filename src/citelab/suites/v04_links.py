"""v0.4 cases: labels, later revisions, chains and the record hash (E-24 to E-54)."""

from typing import Any

from citelab.documents import DocSpec
from citelab.suites.base import Need, case, expect, expect_status, skip
from citelab.suites.context import SEED_LABEL, Ctx
from citelab.suites.v04_support import (
    A_DATE,
    B_DATE,
    C_DATE,
    FOUND_BY_WORDS,
    control,
    ed,
    extra_labels,
    linked,
    need_retain,
    not_linked,
    retained_pair,
    rev2,
    seen,
    state,
    view,
)
from citelab.suites.writes import refused, store

INGEST = (Need.INGEST,)


@case("E-24a", "A retained edition keeps its own labels", needs=INGEST)
def old_edition_keeps_labels(ctx: Ctx) -> None:
    need_retain(ctx)
    wide = extra_labels(ctx, 1)
    a = ed(ctx, "E-24a", "a", A_DATE, labels=wide)
    store(ctx, a)
    b = ed(ctx, "E-24a", "b", B_DATE, supersedes=(a.id,), keep_superseded=True)
    store(ctx, b)
    if a.id not in seen(ctx, a, labels=list(wide), include_superseded=True):
        skip(f"{FOUND_BY_WORDS}: {a.id}")
    view(ctx, {a: False, b: True}, labels=[SEED_LABEL], include_superseded=True)
    view(ctx, {a: True, b: True}, labels=list(wide), include_superseded=True)


@case("E-24b", "A successor with narrower labels is refused", needs=INGEST)
def narrowing_successor_refused(ctx: Ctx) -> None:
    need_retain(ctx)
    other = extra_labels(ctx, 1)[1]
    a = ed(ctx, "E-24b", "a", A_DATE)
    store(ctx, a)
    b = ed(ctx, "E-24b", "b", B_DATE, labels=(other,), supersedes=(a.id,), keep_superseded=True)
    refused(ctx.put(b), 422, "invalid", "labels")
    not_linked(ctx, a)


@case("E-25a", "A later revision that drops a target is refused", needs=INGEST)
def later_revision_drops_target(ctx: Ctx) -> None:
    need_retain(ctx)
    a1, a2 = ed(ctx, "E-25a", "a1", A_DATE), ed(ctx, "E-25a", "a2", A_DATE)
    store(ctx, a1)
    store(ctx, a2)
    b = ed(ctx, "E-25a", "b", B_DATE, supersedes=(a1.id, a2.id), keep_superseded=True)
    store(ctx, b)
    refused(ctx.put(rev2(b, supersedes=(a1.id,))), 422, "invalid", "supersedes")


@case("E-25b", "A later revision that changes effective_date is refused", needs=INGEST)
def later_revision_moves_date(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-25b")
    refused(ctx.put(rev2(b, effective_date="2026-02-01")), 422, "invalid", "effective_date")


@case("E-25c", "A later revision with the same targets leaves them untouched", needs=INGEST)
def later_revision_keeps_links(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-25c")
    keys = ("superseded_by", "valid_until", "superseded_index_version", "updated_at")
    before = {k: state(ctx, a).get(k) for k in keys}
    store(ctx, rev2(b))
    expect({k: state(ctx, a).get(k) for k in keys} == before, "target_relinked")


@case("E-25d", "keep_superseded true with an empty supersedes is refused", needs=INGEST)
def keep_without_targets(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-25d")
    refused(ctx.put(rev2(b), supersedes=[]), 422, "invalid", "keep_superseded")


@case("E-29", "keep_superseded true is hashed, false is the v0.3 record", needs=INGEST)
def keep_superseded_hash(ctx: Ctx) -> None:
    need_retain(ctx)
    a = ed(ctx, "E-29", "a", A_DATE)
    store(ctx, a)
    plain = ed(ctx, "E-29", "b", B_DATE, supersedes=(a.id,))
    kept = plain.with_(keep_superseded=True)
    sha = {}
    runs: dict[str, tuple[DocSpec, dict[str, Any]]] = {
        "true": (kept, {}),
        "false": (plain, {"keep_superseded": False}),
        "absent": (plain, {}),
    }
    for name, (spec, over) in runs.items():
        reply = ctx.put(spec, dry_run=True, **over)
        expect_status(reply, 200, f"dry_run_{name}")
        sha[name] = reply.obj().get("record_sha256")
    expect(sha["true"] == kept.record_sha256(), "true_hash_differs")
    expect(sha["true"] != sha["false"], "true_not_hashed")
    expect(sha["false"] == sha["absent"] == plain.record_sha256(), "false_hashed")


@case("E-36", "A tombstone PUT cannot name a retained edition", needs=INGEST)
def tombstone_names_retained(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-36")
    d = ed(ctx, "E-36", "d", C_DATE, supersedes=(a.id,))
    refused(ctx.put(d), 409, "superseded", "supersedes")


@case("E-39", "A later revision keeps keep_superseded, and a bad value is refused", needs=INGEST)
def keep_superseded_rules(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-39")
    refused(ctx.put(rev2(b, keep_superseded=False)), 422, "invalid", "keep_superseded")
    z = ed(ctx, "E-39", "z", B_DATE)
    refused(ctx.put(z, keep_superseded=True), 422, "invalid", "keep_superseded")
    refused(ctx.put(z, keep_superseded="true"), 422, "invalid", "keep_superseded")


@case("E-40", "A flattened chain (C names A and B) is accepted", needs=INGEST)
def flattened_chain(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-40")
    c = ed(ctx, "E-40", "c", C_DATE, supersedes=(a.id, b.id), keep_superseded=True)
    store(ctx, c)
    linked(ctx, a, b, B_DATE)
    linked(ctx, b, c, C_DATE)


@case("E-46", "One edition that supersedes two shows once from its own date", needs=INGEST)
def merge_of_lineages(ctx: Ctx) -> None:
    need_retain(ctx)
    a1, a2 = ed(ctx, "E-46", "a1", A_DATE), ed(ctx, "E-46", "a2", A_DATE)
    store(ctx, a1)
    store(ctx, a2)
    b = ed(ctx, "E-46", "b", B_DATE, supersedes=(a1.id, a2.id), keep_superseded=True)
    store(ctx, b)
    control(ctx, a1, a2, b)
    view(ctx, {a1: True, a2: True, b: False}, as_of="2025-06-01")
    view(ctx, {a1: False, a2: False, b: True}, as_of="2026-06-01")


@case("E-52", "A later revision cannot narrow below an edition it supersedes", needs=INGEST)
def later_revision_narrows(ctx: Ctx) -> None:
    need_retain(ctx)
    p, v = extra_labels(ctx, 1)
    a = ed(ctx, "E-52", "a", A_DATE, labels=(p,))
    store(ctx, a)
    b = ed(ctx, "E-52", "b", B_DATE, labels=(p,), supersedes=(a.id,), keep_superseded=True)
    store(ctx, b)
    before = state(ctx, b)
    refused(ctx.put(rev2(b, labels=(p, v))), 422, "invalid", "labels")
    after = state(ctx, b)
    expect(after.get("record_sha256") == before.get("record_sha256"), "successor_changed")


@case("E-54", "A later revision without keep_superseded names that field first", needs=INGEST)
def later_revision_field_order(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-54")
    refused(
        ctx.put(rev2(b, keep_superseded=False), supersedes=[]), 422, "invalid", "keep_superseded"
    )
