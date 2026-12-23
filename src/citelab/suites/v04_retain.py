"""v0.4 cases: retaining a superseded edition and the PUT rules around it (E-01 to E-20)."""

from citelab.suites.base import Need, case, expect, expect_status, skip
from citelab.suites.context import Ctx
from citelab.suites.v04_support import (
    A_DATE,
    B_DATE,
    C_DATE,
    control,
    ed,
    need_retain,
    retained_pair,
    rev2,
    state,
    view,
    wait_for_log,
)
from citelab.suites.writes import put_withdrawn, refused, store, version

INGEST = (Need.INGEST,)


@case("E-01", "A supersede PUT without keep_superseded withdraws the target", needs=INGEST)
def tombstone_path(ctx: Ctx) -> None:
    ctx.require_ingest()
    a = ed(ctx, "E-01", "a", A_DATE)
    store(ctx, a)
    store(ctx, ed(ctx, "E-01", "b", B_DATE, supersedes=(a.id,)))
    expect(state(ctx, a).get("state") == "withdrawn", "target_not_withdrawn")
    refused(put_withdrawn(ctx, a), 409, "withdrawn")


@case("E-02", "A tombstone provider refuses keep_superseded true", needs=INGEST)
def tombstone_refuses_keep(ctx: Ctx) -> None:
    ctx.require_ingest()
    if ctx.supports.get("supersedes_mode") == "retain":
        skip("n/a: provider is retain")
    a = ed(ctx, "E-02", "a", A_DATE)
    store(ctx, a)
    b = ed(ctx, "E-02", "b", B_DATE, supersedes=(a.id,), keep_superseded=True)
    refused(ctx.put(b), 422, "unsupported_field", "keep_superseded")


@case("E-03", "A retain PUT keeps the target and links it to the successor", needs=INGEST)
def retain_links_target(ctx: Ctx) -> None:
    need_retain(ctx)
    a = ed(ctx, "E-03", "a", A_DATE)
    store(ctx, a)
    before = state(ctx, a)
    b = ed(ctx, "E-03", "b", B_DATE, supersedes=(a.id,), keep_superseded=True)
    store(ctx, b)
    after = state(ctx, a)
    expect(after.get("state") == "indexed", "target_not_indexed")
    expect(after.get("superseded_by") == b.id, "superseded_by_wrong")
    expect(after.get("valid_until") == B_DATE, "valid_until_wrong")
    same = (after.get("revision"), after.get("record_sha256"))
    expect(same == (before.get("revision"), before.get("record_sha256")), "target_changed")
    expect(
        after.get("superseded_index_version") == state(ctx, b).get("applied_index_version"),
        "superseded_index_version_wrong",
    )


@case("E-11", "A retain PUT moves the index version once", needs=INGEST)
def retain_moves_version_once(ctx: Ctx) -> None:
    need_retain(ctx)
    a = ed(ctx, "E-11", "a", A_DATE)
    store(ctx, a)
    before = version(ctx)
    b = ed(ctx, "E-11", "b", B_DATE, supersedes=(a.id,), keep_superseded=True)
    store(ctx, b)
    after = version(ctx)
    expect(after != before, "index_version_unchanged")
    expect(after == state(ctx, b).get("applied_index_version"), "index_version_moved_again")
    expect(after == state(ctx, a).get("superseded_index_version"), "superseded_index_version_wrong")


@case("E-12", "The exact repeat of a retain PUT is 200 and keeps the index version", needs=INGEST)
def retain_repeat_is_a_noop(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-12")
    before = version(ctx)
    expect_status(ctx.put(b), 200, "repeat")
    expect(version(ctx) == before, "repeat_changed_index_version")


@case("E-13", "The original PUT of a superseded edition is a 200 no-op", needs=INGEST)
def superseded_original_repeat(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-13")
    expect_status(ctx.put(a), 200, "repeat")


@case("E-14", "A new revision of a superseded edition is 409 superseded", needs=INGEST)
def superseded_refuses_revision(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-14")
    refused(ctx.put(rev2(a)), 409, "superseded")


@case("E-15", "A chain keeps every edition and returns each in its own period", needs=INGEST)
def chain_of_editions(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-15")
    c = ed(ctx, "E-15", "c", C_DATE, supersedes=(b.id,), keep_superseded=True)
    store(ctx, c)
    control(ctx, a, b, c)
    view(ctx, {a: False, b: False, c: True})
    view(ctx, {a: False, b: True, c: False}, as_of="2026-06-01")
    view(ctx, {a: True, b: True, c: True}, include_superseded=True)


@case("E-16", "An edition that has a successor cannot get a second one", needs=INGEST)
def no_fork(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-16")
    d = ed(ctx, "E-16", "d", C_DATE, supersedes=(a.id,), keep_superseded=True)
    refused(ctx.put(d), 409, "superseded", "supersedes")


@case("E-17", "A superseded edition cannot supersede its successor or itself", needs=INGEST)
def no_cycle(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-17")
    refused(ctx.put(a.with_(supersedes=(b.id,), keep_superseded=True)), 409, "superseded")
    refused(ctx.put(b.with_(supersedes=(b.id,))), 422, "invalid", "supersedes")


@case("E-18", "A retain PUT naming an unknown id is refused", needs=INGEST)
def retain_unknown_target(ctx: Ctx) -> None:
    need_retain(ctx)
    ghost = ed(ctx, "E-18", "x", A_DATE)
    b = ed(ctx, "E-18", "b", B_DATE, supersedes=(ghost.id,), keep_superseded=True)
    refused(ctx.put(b), 422, "invalid", "supersedes")


@case("E-19", "A tombstone PUT naming an unknown id still leaves a tombstone", needs=INGEST)
def tombstone_unknown_target(ctx: Ctx) -> None:
    ctx.require_ingest()
    ghost = ed(ctx, "E-19", "x", A_DATE)
    store(ctx, ed(ctx, "E-19", "b", B_DATE, supersedes=(ghost.id,)))
    expect(state(ctx, ghost).get("state") == "withdrawn", "unknown_target_not_withdrawn")


@case("E-20", "A retain PUT naming a withdrawn id is 200 and keeps the tombstone", needs=INGEST)
def retain_withdrawn_target(ctx: Ctx) -> None:
    need_retain(ctx)
    a = ed(ctx, "E-20", "a", A_DATE)
    store(ctx, a)
    expect_status(ctx.delete(a.id, "withdrawn"), 200, "delete")
    b = ed(ctx, "E-20", "b", B_DATE, supersedes=(a.id,), keep_superseded=True)
    store(ctx, b)
    expect(state(ctx, a).get("state") == "withdrawn", "target_not_withdrawn")
    if ctx.log_path is not None:
        expect(wait_for_log(ctx, "retain_target_withdrawn"), "withdrawn_target_not_logged")
