"""I5 and I6: what a PUT must refuse, and who may see a stored document."""

import json
from collections.abc import Callable
from datetime import timedelta

from citelab.clients import Reply
from citelab.documents import DocSpec, body_text, content_sha256
from citelab.suites.base import Need, case, expect, expect_status, fail, skip
from citelab.suites.context import SEED_LABEL, Ctx
from citelab.suites.validate_support import (
    BAD_ID,
    MIB,
    TEXT_DEFECTS,
    expect_not_stored,
    expect_refused,
    live_count,
    sized_text,
)

ACCEPTED = (200, 202)
MIN_SIZED = 20  # the smallest limit sized_text can fill
MAX_FILLED = 50  # filling more documents than this takes too long to be worth it


def _put_refused_id(ctx: Ctx, spec: DocSpec) -> Reply:
    """PUT an id the provider must refuse. The journal cannot clean such an id (a correct provider
    refuses its DELETE too), so a provider that stores it is cleaned here."""
    path = f"/v1/documents/{spec.id}"
    reply = ctx.clients.ingest.request("PUT", path, json.dumps(spec.body()).encode())
    if reply.status in ACCEPTED:
        ctx.delete(spec.id, "unrouted")
    return reply


@case("I5.1", "An id outside the pattern or a reserved id is refused", needs=(Need.INGEST,))
def refused_ids(ctx: Ctx) -> None:
    ctx.require_ingest()
    reserved = ctx.limits.get("reserved_ids")
    for ident in [BAD_ID, *(reserved[:1] if isinstance(reserved, list) else [])]:
        spec = ctx.doc("I5.1").with_(id=ident)
        expect_refused(_put_refused_id(ctx, spec), 422, "id", "id")
        expect_not_stored(ctx, ident, "id")


def _text_case(kind: str, text: str) -> None:
    @case(f"I5.2.{kind}", f"Text with {kind.replace('_', ' ')} is refused", needs=(Need.INGEST,))
    def run(ctx: Ctx) -> None:
        ctx.require_ingest()
        spec = ctx.doc(f"I5.2.{kind}", text=text)
        expect_refused(ctx.put(spec), 422, "text", kind)
        expect_not_stored(ctx, spec.id, kind)


for _kind, _text in TEXT_DEFECTS.items():
    _text_case(_kind, _text)


@case("I5.3", "A wrong content_sha256 is refused", needs=(Need.INGEST,))
def sha_mismatch(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I5.3")
    reply = ctx.put(spec, content_sha256=content_sha256(spec.text + "x"))
    expect_status(reply, 422, "sha")
    expect(reply.error == "sha_mismatch", "sha: wrong code")
    expect_not_stored(ctx, spec.id, "sha")


def _date_case(kind: str, make: Callable[[Ctx], str]) -> None:
    @case(f"I5.4.{kind}", f"An effective_date of {kind.replace('_', ' ')} is refused",
          needs=(Need.INGEST,))  # fmt: skip
    def run(ctx: Ctx) -> None:
        ctx.require_ingest()
        spec = ctx.doc(f"I5.4.{kind}", effective_date=make(ctx))
        expect_refused(ctx.put(spec), 422, "effective_date", kind)
        expect_not_stored(ctx, spec.id, kind)


_date_case("two_days_ahead", lambda c: (c.today + timedelta(days=2)).isoformat())
_date_case("week_form", lambda c: "2026-W01")


@case("I5.4.tomorrow", "An effective_date of tomorrow is accepted", needs=(Need.INGEST,))
def tomorrow_accepted(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I5.4.tomorrow", effective_date=(ctx.today + timedelta(days=1)).isoformat())
    reply = ctx.put(spec, dry_run=True)
    expect_status(reply, 200, "tomorrow")
    expect(reply.obj().get("valid") is True, "tomorrow: not valid")


@case("I5.5", "A document of max_document_bytes passes and one byte more is 413",
      needs=(Need.INGEST,))  # fmt: skip
def size_limit(ctx: Ctx) -> None:
    ctx.require_ingest()
    size = ctx.limits.get("max_document_bytes")
    if type(size) is not int or not MIN_SIZED <= size <= MIB:
        skip("n/a: max_document_bytes is absent or out of range")
    exact = ctx.put(ctx.doc("I5.5", "exact", text=sized_text(size)), dry_run=True)
    expect_status(exact, 200, "exact")
    expect(exact.obj().get("valid") is True, "exact: not valid")
    over = ctx.doc("I5.5", "over", text=sized_text(size + 1))
    expect_refused(ctx.put(over), 413, "text", "over")
    expect_not_stored(ctx, over.id, "over")


@case("I5.6", "One document more than max_documents is 413", needs=(Need.INGEST,))
def document_cap(ctx: Ctx) -> None:
    ctx.require_ingest()
    cap = ctx.limits.get("max_documents")
    if type(cap) is not int or not 1 <= cap <= MAX_FILLED:
        skip("n/a: max_documents is absent or out of range")
    held, made = live_count(ctx), []
    try:
        for i in range(cap + 3):
            spec = ctx.doc("I5.6", f"f{i}")
            made.append(spec.id)
            reply = ctx.put(spec)
            if reply.status == 413:
                expect(reply.field == "documents", "cap: wrong field")
                expect(held + i >= cap, "cap: refused below the limit")
                return
            expect(reply.status in ACCEPTED, f"cap: put {reply.failure or reply.status}")
        fail("cap: not enforced")
    finally:  # the store must not stay full for the cases that follow
        for ident in made:
            ctx.delete(ident, "unrouted")


@case("I5.7", "dry_run validates and stores nothing", needs=(Need.INGEST,))
def dry_run(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I5.7")
    reply = ctx.put(spec, dry_run=True)
    expect_status(reply, 200, "dry_run")
    expect(reply.obj().get("valid") is True, "dry_run: not valid")
    expect(reply.obj().get("record_sha256") == spec.record_sha256(), "dry_run: record_sha256")
    expect_not_stored(ctx, spec.id, "dry_run")


@case("I5.8", "A body over max_ingest_body_bytes is 413", needs=(Need.INGEST,))
def body_limit(ctx: Ctx) -> None:
    ctx.require_ingest()
    limit = ctx.limits.get("max_ingest_body_bytes")
    if type(limit) is not int or not 0 < limit <= MIB:
        skip("n/a: max_ingest_body_bytes is absent or out of range")
    spec = ctx.doc("I5.8")
    expect_status(ctx.put(spec, padding="x" * (limit + 1)), 413, "body")
    expect_not_stored(ctx, spec.id, "body")


@case("I6.1", "Empty labels are refused", needs=(Need.INGEST,))
def empty_labels(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I6.1")
    expect_refused(ctx.put(spec, labels=[]), 422, "labels", "labels")
    expect_not_stored(ctx, spec.id, "labels")


@case("I6.2", "A label outside ingest_labels is 403", needs=(Need.INGEST,))
def label_not_allowed(ctx: Ctx) -> None:
    ctx.require_ingest()
    allowed = ctx.caps.get("ingest_labels")
    if not isinstance(allowed, list):
        skip("n/a: ingest_labels is absent")
    denied = "citelab-denied"
    while denied in allowed:
        denied += "x"
    spec = ctx.doc("I6.2", labels=(denied,))
    reply = ctx.put(spec)
    expect_status(reply, 403, "label")
    expect(reply.error == "label_not_allowed", "label: wrong code")
    expect_not_stored(ctx, spec.id, "label")


def _cited(reply: Reply, ident: str) -> bool:
    evidence = reply.obj().get("evidence")
    return isinstance(evidence, list) and any(
        isinstance(e, dict) and e.get("document_id") == ident for e in evidence
    )


@case("I6.3", "A document is visible only to a caller holding all its labels",
      needs=(Need.INGEST,))  # fmt: skip
def all_labels_needed(ctx: Ctx) -> None:
    ctx.require_ingest()
    other = ctx.other_label()
    if other is None:
        skip("n/a: the provider allows only one label")
    text = body_text("Quokka tariff", "The quokka tariff is 77 gold coins per crossing.")
    spec = ctx.doc("I6.3", text=text, labels=(SEED_LABEL, other))
    put = ctx.put(spec)
    expect(put.status in ACCEPTED, f"put {put.failure or put.status}")
    expect(ctx.await_state(spec.id).obj().get("state") == "indexed", "not indexed")
    query = "What is the quokka tariff per crossing?"
    one = ctx.ground(query, [SEED_LABEL])
    both = ctx.ground(query, [SEED_LABEL, other])
    expect(one.status == 200 and both.status == 200, "ground failed")
    expect(not _cited(one, spec.id), "visible with one label")
    expect(_cited(both, spec.id), "hidden with all labels")
