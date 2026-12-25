"""v0.4 cases: capacity, async providers, overload, score gate, null fields, load."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from threading import Barrier, BrokenBarrierError
from typing import Any

from citelab.clients import Reply
from citelab.documents import content_sha256
from citelab.suites.base import Need, case, expect, expect_status, skip
from citelab.suites.context import SEED_LABEL, SEED_QUERY, Ctx
from citelab.suites.read_support import LABELS, nonsense_query
from citelab.suites.v04_support import (
    A_DATE,
    B_DATE,
    ed,
    fill_to_cap,
    need_retain,
    retained_pair,
    rev2,
    seen,
    state,
)
from citelab.suites.writes import refused, store, written

INGEST = (Need.INGEST,)
MAX_BURST = 48
BARRIER_WAIT_S = 10.0
MOMENT = "n/a: committed before the check"


@case("E-28", "Retained editions count toward max_documents", needs=INGEST)
def retained_count_toward_cap(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-28")
    fill_to_cap(ctx, "E-28")
    refused(ctx.put(ed(ctx, "E-28", "z", B_DATE)), 413, "too_large", "documents")


@case("E-48", "An exact repeat at the document cap is still 200", needs=INGEST)
def repeat_at_cap(ctx: Ctx) -> None:
    a, b = retained_pair(ctx, "E-48")
    fill_to_cap(ctx, "E-48")
    expect_status(ctx.put(b), 200, "repeat")


def _async(ctx: Ctx) -> None:
    need_retain(ctx)
    if ctx.supports.get("ingest_async") is not True:
        skip("n/a: provider is synchronous")


@case("E-30", "An async retain PUT leaves the target current until it commits", needs=INGEST)
def async_target_stays_current(ctx: Ctx) -> None:
    _async(ctx)
    a = ed(ctx, "E-30", "a", A_DATE)
    store(ctx, a)
    b = ed(ctx, "E-30", "b", B_DATE, supersedes=(a.id,), keep_superseded=True)
    written(ctx, ctx.put(b), "put")
    got = seen(ctx, a)
    if state(ctx, b).get("state") != "pending":
        skip(MOMENT)
    expect(a.id in got and not got[a.id].get("superseded_by"), "target_hidden_early")
    expect(ctx.await_state(b.id).obj().get("state") == "indexed", "not_indexed")
    expect(a.id not in seen(ctx, a), "edition_returned")


@case("E-31", "A retain PUT naming a target that is only pending is refused", needs=INGEST)
def async_pending_target(ctx: Ctx) -> None:
    _async(ctx)
    a = ed(ctx, "E-31", "a", A_DATE)
    written(ctx, ctx.put(a), "put")
    b = ed(ctx, "E-31", "b", B_DATE, supersedes=(a.id,), keep_superseded=True)
    reply = ctx.put(b)
    if state(ctx, a).get("state") != "pending":
        skip(MOMENT)
    refused(reply, 422, "invalid", "supersedes")


@case("E-37", "A pending revision of a target fails when the retain PUT commits", needs=INGEST)
def async_pending_revision(ctx: Ctx) -> None:
    _async(ctx)
    a = ed(ctx, "E-37", "a", A_DATE)
    store(ctx, a)
    later = rev2(a)
    written(ctx, ctx.put(later), "put")
    if state(ctx, a).get("state") != "pending":
        skip(MOMENT)
    b = ed(ctx, "E-37", "b", B_DATE, supersedes=(a.id,), keep_superseded=True)
    written(ctx, ctx.put(b), "put")
    expect(ctx.await_state(b.id).obj().get("state") == "indexed", "not_indexed")
    got = ctx.await_state(a.id).obj()
    # E8 sets no commit order. Either B commits first and revision 2 fails with superseded,
    # or revision 2 commits first and is the revision that B retains.
    failed = got.get("state") == "failed" and (got.get("error") or {}).get("code") == "superseded"
    expect(got.get("state"), "live_revision_lost")  # a withdrawn or missing target
    expect(got.get("state") == "indexed" or failed, "pending_revision_unsettled")
    expect(got.get("superseded_by") == b.id, "live_revision_lost")
    kept = {1: content_sha256(a.text), 2: content_sha256(later.text)}.get(got.get("revision"))
    expect(kept is not None, "live_revision_lost")
    expect(failed or got.get("content_sha256") == kept, "mixed_revision")


@case("E-72", "A target that is restored but still pending is refused until indexed", needs=INGEST)
def async_pending_restore(ctx: Ctx) -> None:
    _async(ctx)
    a, b = retained_pair(ctx, "E-72")
    expect_status(ctx.delete(a.id, "unrouted"), 200, "unroute")
    written(ctx, ctx.put(a), "put")
    if state(ctx, a).get("state") != "pending":
        skip(MOMENT)
    refused(ctx.put(rev2(b)), 422, "invalid", "supersedes")
    expect(ctx.await_state(a.id).obj().get("state") == "indexed", "not_indexed")
    written(ctx, ctx.put(rev2(b)), "put")


def _shed_total(ctx: Ctx) -> int | None:
    load = ctx.capabilities().obj().get("load")
    value = load.get("shed_total") if isinstance(load, dict) else None
    return value if type(value) is int else None


def _sheds(ctx: Ctx) -> list[Reply]:
    """The 503 replies of one burst of ground calls, shared by the two overload cases."""
    if "v04_sheds" not in ctx.cache:
        limit = ctx.limits.get("max_concurrency")
        size = min(3 * limit, MAX_BURST) if type(limit) is int and limit > 0 else 12
        gate, before = Barrier(size), _shed_total(ctx)

        def one(_: int) -> Reply:
            with suppress(BrokenBarrierError):
                gate.wait(BARRIER_WAIT_S)
            return ctx.ground(nonsense_query(), LABELS)

        with ThreadPoolExecutor(max_workers=size) as pool:
            replies = list(pool.map(one, range(size)))
        ctx.cache["v04_sheds"] = [r for r in replies if r.status == 503]
        ctx.cache["v04_shed_total"] = (before, _shed_total(ctx))
    return ctx.cache["v04_sheds"]


@case("E-47", "A shed request is 503 overloaded and counted in load.shed_total")
def shed_is_overloaded(ctx: Ctx) -> None:
    sheds = _sheds(ctx)
    if not sheds:
        skip("n/a: no overload provoked")
    expect(all(r.error == "overloaded" for r in sheds), "shed_not_overloaded")
    before, after = ctx.cache["v04_shed_total"]
    if before is not None and after is not None:
        expect(after - before >= len(sheds), "shed_total_not_counted")


@case("E-55", "A shed reply sends Retry-After in whole seconds")
def shed_retry_after(ctx: Ctx) -> None:
    sheds = _sheds(ctx)
    if not sheds:
        skip("n/a: no overload provoked")
    expect(all(r.retry_after is not None for r in sheds), "retry_after_not_seconds")


def _found(ctx: Ctx, query: str) -> dict:
    reply = ctx.ground(query, [SEED_LABEL])
    expect_status(reply, 200, "ground")
    return reply.obj() if reply.obj().get("status") == "found" else {}


@case(
    "E-68",
    "A score gated provider sends a boolean low_confidence on every found reply",
    needs=(Need.SEED,),
)
def gated_low_confidence(ctx: Ctx) -> None:
    if ctx.supports.get("score_gated") is not True:
        skip("n/a: provider is not score gated")
    found = [r for q in (SEED_QUERY, "citelab probe", "probe fee") if (r := _found(ctx, q))]
    if not found:
        skip("n/a: no found reply")
    expect(all(type(r.get("low_confidence")) is bool for r in found), "low_confidence_not_boolean")


@case("E-69", "A provider without a score gate may omit low_confidence", needs=(Need.SEED,))
def ungated_low_confidence(ctx: Ctx) -> None:
    if ctx.supports.get("score_gated") is True:
        skip("n/a: provider is score gated")
    found = _found(ctx, SEED_QUERY)
    if not found:
        skip("n/a: no found reply")
    expect(found.get("low_confidence", False) in (True, False), "low_confidence_not_boolean")
    expect(type(found.get("low_confidence", False)) is bool, "low_confidence_not_boolean")


@case("E-73", "A null as_of or include_superseded is 422, never read as absent")
def null_fields(ctx: Ctx) -> None:
    for key in ("as_of", "include_superseded"):
        if ctx.supports.get(key) is not True:
            skip(f"n/a: supports.{key} is not true")
        extra: dict[str, Any] = {key: None}
        refused(ctx.ground(nonsense_query(), LABELS, **extra), 422, "invalid", key)


@case("E-74", "A provider with no admission queue publishes load.queue_max and queue_depth 0")
def load_without_queue(ctx: Ctx) -> None:
    load = ctx.caps.get("load")
    if not isinstance(load, dict):
        skip("n/a: no load published")
    for key in ("queue_depth", "queue_max", "shed_total", "in_flight"):
        expect(key not in load or (type(load[key]) is int and load[key] >= 0), f"load_{key}")
    for key in ("p50_ms", "p95_ms"):
        expect(load.get(key) is None or type(load[key]) is int, f"load_{key}")
    if load.get("queue_max") != 0:
        skip("n/a: provider has an admission queue")
    expect(load.get("queue_depth") == 0, "queue_depth_not_0")
