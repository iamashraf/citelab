"""Errors, limits, overload, deadlines and tracing of the read route (B3.3, S1, S2, S9, S10)."""

import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from threading import Barrier, BrokenBarrierError

from citelab.clients import Reply
from citelab.documents import body_text
from citelab.hostkit.wire import new_traceparent
from citelab.suites.base import STATUSES, Need, case, expect, expect_status, fail, known, skip
from citelab.suites.context import CONTRACT_ID_PATTERN, SEED_PARAGRAPH, SEED_QUERY, Ctx
from citelab.suites.read_support import LABELS, ask, indexed, nonsense_query

ERROR_STATUSES = frozenset({400, 401, 403, 404, 413, 415, 422, 429, 500, 502, 503, 504})
SHED = (429, 503)
MAX_BURST = 48
BARRIER_WAIT_S = 10.0
MAX_QUERY_PROBE = 100_000  # larger limits are not probed: the case would build a huge query
MAX_DEADLINE_PROBE_MS = 600_000
MAX_ITEMS_PROBE = 1_000_000
# TLS 1.3 handshake, connection set-up and the client's own scheduling: not the provider's time
DEADLINE_GRACE_MS = 250
TRACE_WAIT_S = 2.0
MAX_REQUEST_ID = 128
MAX_WRITTEN_ITEMS = 8  # the clamp check writes max_items + 1 documents, so only for small limits


def _limit(ctx: Ctx, key: str, ceiling: int | None = None) -> int:
    """A declared limit. The provider is untrusted: a limit above the ceiling is not probed."""
    value = ctx.limits.get(key)
    if type(value) is not int or value < 1:
        skip(f"n/a: limits.{key} is not declared")
    if ceiling is not None and value > ceiling:
        skip(f"n/a: limits.{key} is too large to probe")
    return value


@case(
    "B3.3",
    "a query over max_query_chars is refused or answered none input_too_long",
    needs=(Need.SEED,),
)
def query_too_long(ctx: Ctx) -> None:
    limit = _limit(ctx, "max_query_chars", MAX_QUERY_PROBE)
    reps = max((limit - len(SEED_QUERY)) // 10 + 1, 1)  # still about the seed, so a search finds it
    reply = ctx.ground(SEED_QUERY + " probe fee" * reps, LABELS)
    if reply.status in (413, 422):
        return
    expect_status(reply, 200, "long_query")
    body = reply.obj()
    expect(body.get("status") == "none", f"long_query_{known(body.get('status'), STATUSES)}")
    expect(body.get("reason") == "input_too_long", "long_query_reason")


@case("S-limits-pattern", "limits.document_id_pattern is the contract pattern", rule="I5")
def id_pattern_published(ctx: Ctx) -> None:
    """The provider's pattern is compared as text, never run: it is untrusted input to a regex."""
    if "document_id_pattern" not in ctx.limits:
        skip("n/a: limits.document_id_pattern is not published")
    published = ctx.limits["document_id_pattern"]
    if published == CONTRACT_ID_PATTERN:
        return
    unanchored = published == CONTRACT_ID_PATTERN[1:-1]
    fail(
        "document_id_pattern has no start or end anchors"
        if unanchored
        else "document_id_pattern differs from the contract pattern"
    )


def _error_replies(ctx: Ctx) -> dict[str, tuple[Reply, set[int]]]:
    read = ctx.clients.read
    post = "/v1/ground"
    body = b'{"query": "x", "labels": ["citelab"], "deadline_ms": 1000}'
    return {
        "no_token": (ctx.clients.probe("read", None).request("GET", "/v1/capabilities"), {401}),
        "invalid_json": (
            read.request("POST", post, b"{not json", headers={"Content-Type": "application/json"}),
            {400, 422},
        ),
        "wrong_content_type": (
            read.request("POST", post, body, headers={"Content-Type": "text/plain"}),
            {415},
        ),
        "empty_labels": (ctx.ground(nonsense_query(), []), {422}),
    }


@case("S1.1", "an error reply has a status from the contract and a JSON body with error")
def error_bodies(ctx: Ctx) -> None:
    for name, (reply, wanted) in _error_replies(ctx).items():
        expect(reply.status in wanted, f"{name}_status_{reply.failure or reply.status}")
        expect(reply.status in ERROR_STATUSES, f"{name}_status_unlisted")
        expect(reply.error, f"{name}_body")


def _burst(ctx: Ctx) -> list[Reply]:
    """3 * max_concurrency ground calls started together. One burst per run, shared by cases."""
    if "burst" not in ctx.cache:
        size = min(3 * _limit(ctx, "max_concurrency"), MAX_BURST)
        gate = Barrier(size)

        def one(_: int) -> Reply:
            with suppress(BrokenBarrierError):  # a thread that never started must not hang the rest
                gate.wait(BARRIER_WAIT_S)
            return ctx.ground(nonsense_query(), LABELS)

        with ThreadPoolExecutor(max_workers=size) as pool:
            ctx.cache["burst"] = list(pool.map(one, range(size)))
    return ctx.cache["burst"]


@case("S1.2", "every 429 or 503 carries Retry-After in whole seconds")
def shed_has_retry_after(ctx: Ctx) -> None:
    shed = [r for r in _burst(ctx) if r.status in SHED]
    if not shed:
        skip("n/a: no overload provoked")
    expect(all(r.retry_after is not None for r in shed), "shed_without_retry_after")


@case("S2.1", "max_items far above the limit is never a 422")
def max_items_not_rejected(ctx: Ctx) -> None:
    reply = ctx.ground(
        nonsense_query(), LABELS, max_items=_limit(ctx, "max_items", MAX_ITEMS_PROBE) * 1000
    )
    expect_status(reply, 200, "max_items")


@case("S2.2", "a burst over max_concurrency gets only 200, 429 or 503")
def burst_statuses(ctx: Ctx) -> None:
    seen = {r.failure or r.status for r in _burst(ctx)}
    expect(
        seen <= {200, *SHED},
        "burst_status_" + "_".join(sorted(str(s) for s in seen - {200, *SHED})),
    )
    if not seen & set(SHED):
        skip("n/a: no overload provoked")


@case("S2.3", "a reply never holds more evidence than limits.max_items", needs=(Need.INGEST,))
def evidence_clamped(ctx: Ctx) -> None:
    ctx.require_ingest()
    limit = _limit(ctx, "max_items")
    if limit > MAX_WRITTEN_ITEMS:
        skip("n/a: limits.max_items is too large to fill with scratch documents")
    text = body_text("Probe fee", SEED_PARAGRAPH)
    specs = [ctx.doc("S2.3", str(i), text=text) for i in range(limit + 1)]
    with indexed(ctx, specs):
        result = ask(ctx, SEED_QUERY, max_items=limit * 1000)
    expect(len(result.evidence) <= limit, "evidence_over_max_items")


@case("S9.1", "a 1 ms deadline is answered at once with 200 or 503")
def tiny_deadline(ctx: Ctx) -> None:
    times = []
    for _ in range(3):  # the best of three keeps one slow handshake from failing the case
        reply = ctx.ground(nonsense_query(), LABELS, deadline_ms=1)
        expect(reply.status in (200, 503), f"deadline_status_{reply.failure or reply.status}")
        times.append(reply.elapsed_ms)
    expect(min(times) <= 1 + DEADLINE_GRACE_MS, "deadline_late")


@case("S9.2", "a deadline above max_deadline_ms is clamped, not refused")
def big_deadline(ctx: Ctx) -> None:
    deadline = _limit(ctx, "max_deadline_ms", MAX_DEADLINE_PROBE_MS) + 1
    expect_status(ctx.ground(nonsense_query(), LABELS, deadline_ms=deadline), 200, "deadline")


@case("S10.1", "the trace id of a traceparent appears in the provider log", needs=(Need.LOG,))
def trace_in_log(ctx: Ctx) -> None:
    trace = new_traceparent()
    expect_status(ctx.ground(nonsense_query(), LABELS, trace=trace), 200, "ground")
    trace_id = trace.split("-")[1]
    end = time.monotonic() + TRACE_WAIT_S
    while trace_id not in ctx.log_text() and time.monotonic() < end:
        time.sleep(0.1)
    expect(trace_id in ctx.log_text(), "trace_not_logged")


@case("S10.2", "a request_id, when present, is a string of at most 128 characters")
def request_id_shape(ctx: Ctx) -> None:
    request_id = ctx.ground(nonsense_query(), LABELS).obj().get("request_id")
    if request_id is not None:
        expect(isinstance(request_id, str) and len(request_id) <= MAX_REQUEST_ID, "request_id")
