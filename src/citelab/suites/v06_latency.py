"""v0.6 cases: latency, shed and timings (V6-1 to V6-10).

V6-3 to V6-5 run only when supports.shed is true (V6-4 and V6-5 also by limits.queue_max) and V6-6
and V6-7 only when supports.timings is true. Q is the seed question, Q2 another one the seed
document answers. A burst is requests sent at the same moment on separate connections.
"""

import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from threading import Barrier, BrokenBarrierError
from typing import Any

from citelab.clients import Reply
from citelab.suites.base import Need, case, expect, expect_status, skip
from citelab.suites.context import SEED_LABEL, SEED_QUERY, Ctx
from citelab.suites.writes import evidence

Q2 = "What does the citelab probe fee cost?"
SEEDED = (Need.SEED,)
PATHS = ("found", "none", "cache_hit")
STAGES = ("retrieve", "queue", "model", "verify")
SLACK_MS = 200  # a reply may arrive this long after its deadline (CASES V6-2)
MIN_SAMPLES = 20  # fewer samples than this: a path carries no p50_ms or p95_ms (CASES V6-1)
FAST_MS = 300  # every reply faster than this: the provider had no model time to show
SHED_MS = 500
CLOSE_S = 0.3
BARRIER_WAIT_S = 5.0
LATER_MS = 1000
RETRY_S = 0.05


def whole(value: object, low: int = 0) -> bool:
    return type(value) is int and value >= low


def positive(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and value > 0


def section(caps: dict[str, Any], key: str) -> dict[str, Any]:
    """A capabilities object that is present: it must be an object. {} when it is absent."""
    value = caps.get(key, {})
    expect(isinstance(value, dict), f"{key}_not_object")
    return value


def need_flag(ctx: Ctx, flag: str) -> None:
    if ctx.supports.get(flag) is not True:
        skip(f"n/a: supports.{flag} is not true")


def queue_max(ctx: Ctx) -> int:
    value = ctx.limits.get("queue_max")
    return value if whole(value) else -1


def burst(ctx: Ctx, queries: list[str], **extra: Any) -> list[Reply]:
    """One ground call per query, all started at the same moment on their own connections."""
    ctx.clients.read  # noqa: B018  # build the client before the threads share it
    gate = Barrier(len(queries))

    def one(query: str) -> Reply:
        with suppress(BrokenBarrierError):  # a thread that never started must not hang the rest
            gate.wait(BARRIER_WAIT_S)
        return ctx.ground(query, [SEED_LABEL], **extra)

    with ThreadPoolExecutor(max_workers=len(queries)) as pool:
        return list(pool.map(one, queries))


def shed_body(reply: Reply) -> None:
    """A 429 is busy and a 503 is overloaded, each with retry_after_ms and Retry-After."""
    expect(reply.error == ("busy" if reply.status == 429 else "overloaded"), "shed_error_code")
    expect(whole(reply.obj().get("retry_after_ms")), "retry_after_ms_missing")
    expect(reply.retry_after is not None, "retry_after_missing")


def stats(body: dict[str, Any], what: str) -> None:
    """latency.found, none or cache_hit: samples >= 0, percentiles from MIN_SAMPLES, p50 <= p95."""
    samples = body.get("samples")
    expect(whole(samples), f"{what}_samples")
    low, high = body.get("p50_ms"), body.get("p95_ms")
    expect((low is None and high is None) or samples >= MIN_SAMPLES, f"{what}_percentiles_early")
    if low is not None and high is not None:
        expect(whole(low) and whole(high) and low <= high, f"{what}_p50_over_p95")


@case("V6-1", "latency, limits and the shed and timings flags are well formed")
def capabilities_shape(ctx: Ctx) -> None:
    caps = ctx.caps
    latency = section(caps, "latency")
    if latency:
        expect(positive(latency.get("window_s")), "window_s")
    for path in PATHS:
        if path in latency:
            expect(isinstance(latency[path], dict), f"{path}_not_object")
            stats(latency[path], path)
    for key in ("deadline_declines", "sheds"):
        expect(key not in latency or whole(latency[key]), key)
    expect(type(latency.get("model_resident", True)) is bool, "model_resident")
    for flag in ("shed", "timings"):
        expect(type(ctx.supports.get(flag, True)) is bool, f"{flag}_not_boolean")
    limits, load = ctx.limits, section(caps, "load")
    model, inflight = limits.get("model_concurrency"), limits.get("max_inflight")
    expect(model is None or whole(model, 1), "model_concurrency")
    if model is not None and inflight is not None:
        expect(whole(inflight) and inflight >= model, "max_inflight_below_model_concurrency")
    expect(limits.get("queue_max") is None or whole(limits["queue_max"]), "queue_max")
    if "queue_max" in limits and "queue_max" in load:
        expect(limits["queue_max"] == load["queue_max"], "queue_max_differs")
    if model is not None and "max_concurrency" in limits:
        expect(limits["max_concurrency"] == model, "max_concurrency_not_model_concurrency")
    for rate in ("cache_hit_rps", "retrieve_rps", "model_rps"):
        if rate in load:
            expect(isinstance(load[rate], dict), f"{rate}_not_object")
            expect(positive(load[rate].get("window_s")), f"{rate}_window_s")
            expect(whole(load[rate].get("samples"), 1), f"{rate}_samples")
    minor = re.fullmatch(r"0\.(\d+)", str(caps.get("contract")))
    expect(minor and int(minor[1]) >= 6, "contract_not_0_6")


@case(
    "V6-2",
    "An admitted reply arrives by its deadline and a spent one is none, deadline",
    needs=SEEDED,
)
def deadline_is_kept(ctx: Ctx) -> None:
    slow = False
    # both only for a provider that takes them (the flag citetrail uses): each call does model work
    work = {"cache": "bypass", "timings": False} if ctx.supports.get("timings") is True else {}
    for deadline in (1500, 3000, 4500):
        reply = ctx.ground(SEED_QUERY, [SEED_LABEL], deadline, **work)
        if reply.status in (429, 503):  # a shed is legal and not held to the deadline
            shed_body(reply)
            continue
        expect_status(reply, 200, "ground")
        expect(reply.elapsed_ms <= deadline + SLACK_MS, "reply_after_deadline")
        body = reply.obj()
        if body.get("status") == "none":
            expect(body.get("reason") == "deadline", "none_not_deadline")
        slow = slow or reply.elapsed_ms > FAST_MS
    if not slow:
        skip("n/a: no model time to show")


@case(
    "V6-3",
    "A burst of 6 gets only 200, 429 busy or 503 overloaded, and the sheds are quick",
    needs=SEEDED,
)
def burst_is_shed(ctx: Ctx) -> None:
    need_flag(ctx, "shed")
    replies = burst(ctx, [SEED_QUERY] * 6, deadline_ms=4500, cache="bypass")
    for reply in replies:
        if reply.status == 200 or (reply.status == 503 and reply.error == "unavailable"):
            continue
        expect(reply.status in (429, 503), f"status_{reply.failure or reply.status}")
        shed_body(reply)
        # a queued job dropped after waiting answers by its own deadline, not at once
        queued = reply.status == 503 and queue_max(ctx) >= 1
        expect(reply.elapsed_ms < (4500 + SLACK_MS if queued else SHED_MS), "shed_slow")
    expect(any(r.status == 200 for r in replies), "no_reply_200")


@case(
    "V6-4", "With no queue the second of two is 200 or 429, and the slot comes back", needs=SEEDED
)
def no_queue(ctx: Ctx) -> None:
    need_flag(ctx, "shed")
    if queue_max(ctx) != 0:
        skip("n/a: limits.queue_max is not 0")
    replies = burst(ctx, [SEED_QUERY, Q2])
    expect(any(r.status == 200 for r in replies), "no_reply_200")
    for reply in replies:
        if reply.status != 200:
            expect(reply.status == 429, f"status_{reply.failure or reply.status}")
            expect(reply.retry_after is not None, "retry_after_missing")
    if any(r.status == 429 for r in replies):
        expect_status(ctx.ground(Q2, [SEED_LABEL]), 200, "slot_not_free")


@case("V6-5", "With a queue both of two are 200 and never 429", needs=SEEDED)
def with_queue(ctx: Ctx) -> str | None:
    need_flag(ctx, "shed")
    if queue_max(ctx) < 1:
        skip("n/a: limits.queue_max is below 1")
    replies = burst(ctx, [SEED_QUERY, Q2], deadline_ms=10000)
    expect(all(r.status != 429 for r in replies), "busy_with_a_queue")
    shed = [r for r in replies if r.status == 503 and r.error == "overloaded"]
    for reply in replies:
        expect(reply in shed or reply.status == 200, f"status_{reply.failure or reply.status}")
    return "note_overloaded" if shed else None


def asked(ctx: Ctx, query: str, **extra: Any) -> tuple[Reply, dict[str, Any]]:
    reply = ctx.ground(query, [SEED_LABEL], **extra)
    expect_status(reply, 200, "ground")
    return reply, reply.obj()


@case(
    "V6-6",
    "cache is miss, hit and miss for a repeat and a bypass, which cites the same documents",
    needs=SEEDED,
)
def cache_and_bypass(ctx: Ctx) -> str | None:
    need_flag(ctx, "timings")
    query = (
        f"{SEED_QUERY} Ref {ctx.run_id}"  # a question no earlier case asked: the first is a miss
    )
    first, second = (asked(ctx, query, timings=True)[1] for _ in range(2))
    bypass_reply, bypass = asked(ctx, query, timings=True, cache="bypass")
    if second.get("cache") == "miss" and "cache_hit" not in section(ctx.caps, "latency"):
        skip("n/a: no answer cache advertised")
    expect(
        [first.get("cache"), second.get("cache"), bypass.get("cache")] == ["miss", "hit", "miss"],
        "cache_field",
    )
    expect(bypass.get("status") == second.get("status"), "bypass_status_changed")
    ids = [e.get("document_id") for e in evidence(bypass_reply)]
    expect(
        ids == [e.get("document_id") for e in second.get("evidence", [])], "bypass_document_changed"
    )
    expect("cache" not in asked(ctx, query)[1], "cache_without_timings")
    same = [e.get("text") for e in bypass.get("evidence", [])] == [
        e.get("text") for e in second["evidence"]
    ]
    return None if same else "note_text_differs"


@case("V6-7", "timings_ms is sent only when asked and its stage times add up", needs=SEEDED)
def timings(ctx: Ctx) -> None:
    need_flag(ctx, "timings")
    expect("timings_ms" not in asked(ctx, SEED_QUERY)[1], "timings_unasked")
    reply, body = asked(ctx, SEED_QUERY, timings=True)
    times = body.get("timings_ms")
    expect(isinstance(times, dict), "timings_missing")
    expect(all(whole(times.get(k)) for k in (*STAGES, "total")), "timings_not_integers")
    total, parts = times["total"], sum(times[k] for k in STAGES)
    expect(parts <= total, "stages_over_total")
    expect(total - parts <= max(25, total * 0.05), "gap_over_limit")
    if body.get("cache") == "hit":
        expect(all(times[k] == 0 for k in ("queue", "model", "verify")), "hit_has_stage_time")
    expect(total <= reply.elapsed_ms, "total_over_client_time")


@case("V6-8", "A request the client closed frees its slot", needs=SEEDED)
def abandoned_frees_the_slot(ctx: Ctx) -> None:
    labels = [SEED_LABEL]
    base, _ = asked(ctx, Q2, cache="bypass")  # the service time of Q2 alone
    gone = ctx.ground(SEED_QUERY, labels, 4500, timeout=CLOSE_S, cache="bypass")
    if gone.status == 200:
        skip("n/a: answered before the client closed")
    closed = time.monotonic()
    while True:  # a provider may take a moment to see the close: a 429 is retried for LATER_MS
        reply = ctx.ground(Q2, labels, cache="bypass")
        since = (time.monotonic() - closed) * 1000
        if reply.status != 429 or since > LATER_MS:
            break
        time.sleep(RETRY_S)
    expect_status(reply, 200, "second_request")
    expect(since <= LATER_MS + base.elapsed_ms, "slot_not_free")


@case("V6-9", "A purge reaches an in-flight reply and every later one")
def purge(ctx: Ctx) -> None:
    skip("no purge identity")


@case("V6-10", "A host reads 429 and 503 as defer, not a failure")
def host_reads_shed(ctx: Ctx) -> None:
    skip("host case, not run")
