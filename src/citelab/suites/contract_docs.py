"""Contract cases for revisions (I2), delete and tombstones (I3), supersedes (I4), async (I7)."""

from citelab.suites.base import Need, case, expect, expect_status, skip
from citelab.suites.context import SEED_LABEL, Ctx
from citelab.suites.writes import (
    OTHER_TEXT,
    evidence,
    note,
    put_withdrawn,
    refused,
    rule_question,
    store,
    version,
    words,
    written,
)


@case("I2.1", "An absent revision is stored as revision 1", needs=(Need.INGEST,))
def revision_defaults_to_one(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I2.1")
    store(ctx, spec)
    expect(ctx.get(spec.id).obj().get("revision") == 1, "revision_not_1")


@case("I2.2", "A lower revision of a live document is a stale revision", needs=(Need.INGEST,))
def lower_revision_is_stale(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I2.2", revision=2)
    store(ctx, spec)
    refused(ctx.put(spec.with_(revision=1, text=OTHER_TEXT)), 409, "stale_revision")


@case("I2.3", "An equal revision with another record is a revision conflict", needs=(Need.INGEST,))
def equal_revision_conflicts(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I2.3", revision=1)
    store(ctx, spec)
    refused(ctx.put(spec.with_(text=OTHER_TEXT)), 409, "revision_conflict")


@case("I2.4", "An exact repeat is 200 and keeps the index version", needs=(Need.INGEST,))
def exact_repeat_is_a_noop(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I2.4", revision=1)
    store(ctx, spec)
    before = version(ctx)
    expect_status(ctx.put(spec), 200, "repeat")
    expect(version(ctx) == before, "index_version_changed")


@case("I2.5", "The same text and revision with other labels is a conflict", needs=(Need.INGEST,))
def label_change_conflicts(ctx: Ctx) -> None:
    ctx.require_ingest()
    label = ctx.other_label()
    if label is None:
        skip("n/a: the provider allows only one label")
    spec = ctx.doc("I2.5", revision=1)
    store(ctx, spec)
    expect_status(ctx.put(spec.with_(labels=(SEED_LABEL, label))), 409, "label_change")


@case("I2.6", "A dry run returns the record_sha256 the host computes", needs=(Need.INGEST,))
def dry_run_record_hash(ctx: Ctx) -> None:
    ctx.require_ingest()
    old = ctx.doc("I2.6", "old")
    spec = ctx.doc("I2.6", tags=("probe-tag",), supersedes=(old.id,))
    reply = ctx.put(spec, dry_run=True)
    expect_status(reply, 200, "dry_run")
    expect(reply.obj().get("record_sha256") == spec.record_sha256(), "record_sha256_differs")
    expect_status(ctx.get(spec.id), 404, "dry_run_stored")


@case("I3.1", "Deleting twice gives 200 and the same state both times", needs=(Need.INGEST,))
def delete_twice(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I3.1")
    store(ctx, spec)
    first, second = ctx.delete(spec.id, "withdrawn"), ctx.delete(spec.id, "withdrawn")
    expect_status(first, 200, "first_delete")
    expect_status(second, 200, "second_delete")
    expect(first.obj().get("state") == second.obj().get("state") == "withdrawn", "state_differs")


@case("I3.2", "A withdrawn id refuses a higher revision", needs=(Need.INGEST,))
def withdrawn_id_stays_withdrawn(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I3.2")
    store(ctx, spec)
    gone = ctx.delete(spec.id, "withdrawn")
    expect_status(gone, 200, "delete")
    expect(isinstance(gone.obj().get("withdrawn_index_version"), str), "no_withdrawn_version")
    refused(put_withdrawn(ctx, spec.with_(revision=2)), 409, "withdrawn")


@case("I3.3", "A withdrawn document is never cited again", needs=(Need.INGEST,))
def withdrawn_is_not_cited(ctx: Ctx) -> None:
    ctx.require_ingest()
    terms = words(ctx, "a")
    spec = note(ctx, "I3.3", terms)
    store(ctx, spec)
    ask = rule_question(terms)
    if spec.id not in [e.get("document_id") for e in evidence(ctx.ground(ask, [SEED_LABEL]))]:
        skip("n/a: the provider did not find the document by its own words")
    expect_status(ctx.delete(spec.id, "withdrawn"), 200, "delete")
    cited = [e.get("document_id") for e in evidence(ctx.ground(ask, [SEED_LABEL]))]
    expect(spec.id not in cited, "withdrawn_cited")


@case("I3.4", "Deleting as unrouted lets the id be written again", needs=(Need.INGEST,))
def unrouted_frees_the_id(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I3.4")
    store(ctx, spec)
    gone = ctx.delete(spec.id, "unrouted")
    expect_status(gone, 200, "delete")
    expect(gone.obj().get("state") in ("unrouted", None), "state_not_unrouted")
    written(ctx, ctx.put(spec), "put_again")


@case("I3.5", "Deleting an unknown id leaves a tombstone", needs=(Need.INGEST,))
def unknown_id_gets_a_tombstone(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I3.5")
    gone = ctx.delete(spec.id, "withdrawn")
    expect_status(gone, 200, "delete")
    expect(gone.obj().get("state") == "withdrawn", "state_not_withdrawn")
    refused(put_withdrawn(ctx, spec), 409, "withdrawn")


@case("I4.1", "Superseding withdraws the old document in one step", needs=(Need.INGEST,))
def supersede_withdraws_old(ctx: Ctx) -> None:
    ctx.require_ingest()
    old = ctx.doc("I4.1", "old")
    store(ctx, old)
    before = version(ctx)
    new = ctx.doc("I4.1", "new", supersedes=(old.id,))
    store(ctx, new)
    expect(ctx.get(old.id).obj().get("state") == "withdrawn", "old_not_withdrawn")
    after = version(ctx)
    expect(after != before, "index_version_unchanged")
    expect_status(ctx.put(new), 200, "repeat")
    expect(version(ctx) == after, "repeat_changed_index_version")


@case("I4.2", "A refused PUT with supersedes changes nothing", needs=(Need.INGEST,))
def refused_supersede_keeps_old(ctx: Ctx) -> None:
    ctx.require_ingest()
    old = ctx.doc("I4.2", "old")
    store(ctx, old)
    new = ctx.doc("I4.2", "new", supersedes=(old.id,))
    expect_status(ctx.put(new, content_sha256="0" * 64), 422, "bad_hash")
    expect(ctx.get(old.id).obj().get("state") == "indexed", "old_changed")


@case("I4.3", "A document cannot supersede itself", needs=(Need.INGEST,))
def supersede_self(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I4.3")
    refused(ctx.put(spec.with_(supersedes=(spec.id,))), 422, field="supersedes")


@case("I4.4", "A supersedes entry with a bad id is refused", needs=(Need.INGEST,))
def supersede_bad_id(ctx: Ctx) -> None:
    ctx.require_ingest()
    refused(ctx.put(ctx.doc("I4.4", supersedes=("BAD-ID",))), 422, field="supersedes")


@case("I7.1", "A write is 200, or 202 then indexed when asynchronous", needs=(Need.INGEST,))
def write_status_and_state(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I7.1")
    reply = ctx.put(spec)
    if ctx.supports.get("ingest_async") is not True:
        expect_status(reply, 200, "put")
        expect(ctx.get(spec.id).obj().get("state") == "indexed", "sync_not_indexed")
        return
    expect_status(reply, 202, "put")
    expect(reply.obj().get("state") == "pending", "state_not_pending")
    final = ctx.await_state(spec.id).obj()
    failed = final.get("state") == "failed" and isinstance(final.get("error"), dict)
    expect(final.get("state") == "indexed" or failed, "never_indexed")


@case("I7.2", "A read never shows two revisions of one document", needs=(Need.INGEST,))
def one_revision_visible(ctx: Ctx) -> None:
    ctx.require_ingest()
    old_terms, new_terms = words(ctx, "a"), words(ctx, "b")
    first = note(ctx, "I7.2", old_terms, revision=1)
    store(ctx, first)
    store(ctx, note(ctx, "I7.2", new_terms, revision=2))
    new_ask = rule_question(new_terms)
    fresh = [
        e for e in evidence(ctx.ground(new_ask, [SEED_LABEL])) if e.get("document_id") == first.id
    ]
    if not fresh:
        skip("n/a: the provider did not find the document by its own words")
    cited = evidence(ctx.ground(rule_question(old_terms), [SEED_LABEL]))
    mine = [e for e in cited if e.get("document_id") == first.id]
    old_word = old_terms.split()[0]
    expect(all(old_word not in str(e.get("text")).lower() for e in mine), "old_revision_visible")
    expect(len(mine) <= 1, "two_revisions_cited")


@case("I7.3", "A repeated write never changes the index version", needs=(Need.INGEST,))
def noop_keeps_index_version(ctx: Ctx) -> None:
    ctx.require_ingest()
    first = ctx.doc("I7.3", revision=1)
    store(ctx, first)
    second = first.with_(revision=2, text=OTHER_TEXT)
    store(ctx, second)
    before = version(ctx)
    expect_status(ctx.put(second), 200, "repeat")
    expect(version(ctx) == before, "repeat_put_changed_index_version")
    expect_status(ctx.delete(first.id, "withdrawn"), 200, "delete")
    withdrawn = version(ctx)
    expect_status(ctx.delete(first.id, "withdrawn"), 200, "repeat_delete")
    expect(version(ctx) == withdrawn, "repeat_delete_changed_index_version")
