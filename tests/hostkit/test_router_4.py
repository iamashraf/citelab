import threading
import time

from router_support import ask, http_router


def test_int_a_new_index_version_makes_the_router_read_capabilities_again(two):
    p, _ = two
    router = http_router(two)
    ask(router)
    assert p.caps_calls == 1
    p.mode = "new_index_version"
    ask(router)
    assert p.caps_calls == 1
    p.mode = "found"
    ask(router)
    assert p.caps_calls == 2


def test_int_unsupported_as_of_goes_to_a_provider_that_supports_it(two):
    p, f = two
    p.supports = {}
    r = ask(http_router(two), as_of="2025-01-01")
    assert r.provider == "second" and r.attempts == (("primary", "unsupported_as_of"),)
    assert p.calls == 0


def test_int_include_superseded_is_not_sent_to_a_provider_that_does_not_declare_it(two):
    r = ask(http_router(two), include_superseded=True)  # the fake declares it false
    assert r.status == "unavailable" and r.reason == "unsupported_include_superseded"


def test_int_one_trace_id_follows_the_call_through_a_fallback(two):
    p, f = two
    p.mode = "5xx"
    ask(http_router(two))
    assert p.headers[0]["traceparent"] == f.headers[0]["traceparent"]


def test_int_max_items_is_clamped_to_the_provider_limit_through_the_router(two):
    p, _ = two
    ask(http_router(two), max_items=50)
    assert p.requests[0]["max_items"] == 5


def test_int_bulkhead_holds_the_provider_to_its_max_concurrency(two):
    p, f = two
    p.mode, p.delay, p.limits = "slow", 0.4, {"max_concurrency": 1}
    router = http_router(two)
    out = []
    threads = [threading.Thread(target=lambda: out.append(ask(router, deadline_ms=3000)))
               for _ in range(3)]  # fmt: skip
    for t in threads:
        t.start()
        time.sleep(0.1)
    for t in threads:
        t.join(10)
    assert p.peak == 1 and sorted(r.provider for r in out) == ["primary", "second", "second"]
    assert all(r.status == "found" for r in out)


def test_int_a_slow_primary_leaves_the_fallback_part_of_the_deadline(two):
    p, f = two
    p.mode, p.delay = "slow", 3.0
    r = ask(http_router(two), deadline_ms=300)
    assert r.status == "found" and f.calls == 1
