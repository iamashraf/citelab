"""Contract cases for the document listing and the audit line (I8)."""

import time
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from citelab.suites.base import Need, case, expect, expect_status, fail, skip
from citelab.suites.context import Ctx
from citelab.suites.writes import iso, refused, since_at, store, stored_at, updated_at

MAX_PAGES = 100
KEYS = ("id", "revision", "state", "content_sha256", "record_sha256", "labels", "supersedes")
LOG_WAIT_S = 2.0
GAP_S = 1.2  # more than the 1 s a provider may floor the filter by, so a floor of 1.5 s shows


def _records(ctx: Ctx, **params: str) -> list[dict[str, Any]]:
    """Every record of the listing, following next, at most MAX_PAGES pages."""
    found: list[dict[str, Any]] = []
    cursor: str | None = None
    for _ in range(MAX_PAGES):
        query = urlencode({**params, **({"cursor": cursor} if cursor else {})})
        reply = ctx.clients.ingest.request("GET", f"/v1/documents?{query}")
        expect_status(reply, 200, "list")
        body = reply.obj()
        page = body.get("documents")
        expect(isinstance(page, list) and all(isinstance(d, dict) for d in page), "bad_documents")
        found += page or []
        cursor = body.get("next")
        if not cursor:
            return found
        expect(isinstance(cursor, str), "bad_next")
    fail("listing_does_not_end")


def _ids(records: list[dict[str, Any]]) -> list[str]:
    return [str(r.get("id")) for r in records]


@case("I8.1", "A listing shows each record's fields and never its text", needs=(Need.INGEST,))
def listing_fields(ctx: Ctx) -> None:
    ctx.require_ingest()
    specs = [ctx.doc("I8.1", "a"), ctx.doc("I8.1", "b")]
    for spec in specs:
        store(ctx, spec)
    records = _records(ctx)
    expect(all("text" not in r for r in records), "list_has_text")
    by_id = {str(r.get("id")): r for r in records}
    for spec in specs:
        expect(spec.id in by_id, "record_missing")
        expect(all(key in by_id[spec.id] for key in KEYS), "record_field_missing")


@case("I8.2", "The state filter returns only that state", needs=(Need.INGEST,))
def state_filter(ctx: Ctx) -> None:
    ctx.require_ingest()
    live, gone = ctx.doc("I8.2", "live"), ctx.doc("I8.2", "gone")
    store(ctx, live)
    store(ctx, gone)
    expect_status(ctx.delete(gone.id, "withdrawn"), 200, "delete")
    for state, want, other in (("indexed", live.id, gone.id), ("withdrawn", gone.id, live.id)):
        records = _records(ctx, state=state)
        expect(all(r.get("state") == state for r in records), f"{state}_filter_leaks")
        expect(want in _ids(records) and other not in _ids(records), f"{state}_filter_wrong")


@case("I8.3", "updated_since without a time zone is refused", needs=(Need.INGEST,))
def updated_since_needs_a_zone(ctx: Ctx) -> None:
    ctx.require_ingest()
    refused(ctx.list(updated_since="2020-01-01T00:00:00"), 422, field="updated_since")


@case("I8.4", "updated_since in the future lists nothing", needs=(Need.INGEST,))
def updated_since_future(ctx: Ctx) -> None:
    ctx.require_ingest()
    store(ctx, ctx.doc("I8.4"))
    later = (datetime.now(UTC) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    expect(_records(ctx, updated_since=later) == [], "future_listing_not_empty")


@case("I8.7", "updated_since equal to a record's updated_at lists the record", needs=(Need.INGEST,))
def updated_since_just_before(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec, at = stored_at(ctx, lambda n: ctx.doc("I8.7", str(n)))
    expect(spec.id in _ids(_records(ctx, updated_since=since_at(at))), "record_at_filter_missing")


@case("I8.7b", "Two lists with the same updated_since are equal", needs=(Need.INGEST,))
def updated_since_repeatable(ctx: Ctx) -> None:
    ctx.require_ingest()
    first_doc, at = stored_at(ctx, lambda n: ctx.doc("I8.7b", f"a{n}"))
    second_doc = ctx.doc("I8.7b", "b")
    # a second write is never stamped before the first, so a constant or backwards stamp shows
    expect(updated_at(store(ctx, second_doc)) >= at, "updated_at_went_back")
    mine = {first_doc.id, second_doc.id}
    since = since_at(at)

    def listed() -> list[tuple[Any, ...]]:
        # only this case's records: a second writer on a shared scratch provider may add others
        return [
            tuple(r.get(k) for k in ("id", "revision", "state", "content_sha256"))
            for r in _records(ctx, updated_since=since)
            if r.get("id") in mine
        ]

    first = listed()
    expect({row[0] for row in first} == mine, "record_at_filter_missing")
    expect(listed() == first, "equal_filters_unequal_lists")


@case(
    "I8.7c",
    "updated_since 1.2 s after a record's updated_at does not list it",
    needs=(Need.INGEST,),
)
def updated_since_after_gap(ctx: Ctx) -> None:
    ctx.require_ingest()
    spec = ctx.doc("I8.7c")
    at = updated_at(store(ctx, spec))
    # a provider may floor the filter by 1 s at most, so a record 1.2 s older is out. The wait
    # keeps the filter in the past, for a provider that clamps it to its own now.
    time.sleep(GAP_S)
    since = iso(at + timedelta(seconds=GAP_S))
    expect(
        spec.id not in _ids(_records(ctx, updated_since=since)), "record_older_than_filter_listed"
    )


@case("I8.5", "Following next visits every record once in id order", needs=(Need.INGEST,))
def cursor_walk(ctx: Ctx) -> None:
    ctx.require_ingest()
    cap = ctx.limits.get("max_documents")
    if isinstance(cap, int) and cap < 8:
        skip("n/a: limits.max_documents is too small for a paged listing")
    specs = [ctx.doc("I8.5", str(n)) for n in range(7)]
    for spec in specs:
        store(ctx, spec)
    ids = _ids(_records(ctx))
    expect(all(a < b for a, b in zip(ids, ids[1:], strict=False)), "ids_not_strictly_ascending")
    expect(all(spec.id in ids for spec in specs), "record_missing")


@case(
    "I8.6", "A write's audit line holds the id and no document text", needs=(Need.INGEST, Need.LOG)
)
def audit_line_has_no_text(ctx: Ctx) -> None:
    ctx.require_ingest()
    marker = f"zorblax{ctx.run_id}"
    spec = ctx.doc("I8.6", text=f"# Quasar ledger\n\nThe {marker} entry is closed.\n")
    store(ctx, spec)
    end = time.monotonic() + LOG_WAIT_S
    lines = [x for x in ctx.log_text().splitlines() if spec.id in x]
    while not lines and time.monotonic() < end:
        time.sleep(0.1)
        lines = [x for x in ctx.log_text().splitlines() if spec.id in x]
    expect(lines, "audit_line_missing")
    # the id starts with a label value, so it is cut out before the label is searched for
    shown = " ".join(lines).replace(spec.id, "").lower()
    secrets = (marker, "quasar", "ledger", *spec.labels)
    expect(not any(word in shown for word in secrets), "audit_line_leaks_document")
