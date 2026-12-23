import threading
import time

import pytest
from router_support import Clock, Registrable, Stub, ask, down, entry, http_router, res

from citelab.hostkit.results import ContractMismatch, ProviderUnavailable, Result
from citelab.hostkit.router import Breaker, Router
from citelab.hostkit.wire import TRACEPARENT_RE


def test_unit_evidence_ids_take_the_host_config_name_not_the_self_declared_one():
    ev = ({"id": "evil:doc@2026-01-01", "text": "t", "labels": ["public"]},)
    p = Stub(Result("found", None, ev, "v1", {"name": "evil", "version": "1"}))
    r = ask(Router([entry("cards", p)]))
    assert [e["id"] for e in r.result.evidence] == ["cards:doc@2026-01-01"]


def test_unit_duplicate_ids_after_namespacing_reject_the_reply_and_count_as_a_failure():
    ev = tuple({"id": i, "text": "t", "labels": ["public"]} for i in ("a:doc", "b:doc"))
    dup = Result("found", None, ev, "v1", {"name": "p", "version": "1"})
    p, f = Stub(dup, dup), Stub(res(ids=("z",)))
    router = Router([entry("p", p), entry("f", f, "fallback")], breaker_threshold=2)
    r = ask(router)
    assert r.provider == "f" and r.attempts == (("p", "duplicate_id"),)
    ask(router)
    assert ask(router).attempts == (("p", "breaker_open"),)


@pytest.mark.parametrize(
    "field, kw",
    [("as_of", {"as_of": "2025-01-01"}), ("include_superseded", {"include_superseded": True})],
)
def test_unit_a_narrowing_field_is_never_sent_to_a_provider_that_does_not_support_it(field, kw):
    p = Stub(supports={})
    f = Stub(res(ids=("z",)))
    r = ask(Router([entry("p", p), entry("f", f, "fallback")]), **kw)
    assert r.provider == "f" and r.attempts == (("p", f"unsupported_{field}"),) and p.calls == []


def test_unit_nobody_supports_as_of_is_unavailable_never_a_current_answer():
    p = Stub()
    assert p.capabilities is not None
    p.capabilities["supports"] = {}
    r = ask(Router([entry("p", p)]), as_of="2024-01-01")
    assert r.status == "unavailable" and r.reason == "unsupported_as_of" and p.calls == []


def test_unit_a_429_does_not_open_the_breaker_and_retry_after_is_honoured():
    clock = Clock()
    busy = ProviderUnavailable("http_429", 10)
    p = Stub(busy, res(), res(), clock=clock)
    router = Router([entry("p", p), entry("f", Stub(), "fallback")], breaker_threshold=1,
                    clock=clock)  # fmt: skip
    assert ask(router).attempts == (("p", "http_429"),)
    assert ask(router).attempts == (("p", "retry_after"),) and len(p.calls) == 1
    clock.t = 11
    r = ask(router)  # the breaker never opened: a 429 is not a failure
    assert r.provider == "p" and len(p.calls) == 2


def test_unit_five_hundred_and_three_with_retry_after_is_a_failure_and_is_honoured():
    clock = Clock()
    p = Stub(ProviderUnavailable("http_503", 5), res(), clock=clock)
    router = Router([entry("p", p), entry("f", Stub(), "fallback")], breaker_threshold=1,
                    breaker_cooldown_s=1, clock=clock)  # fmt: skip
    ask(router)
    clock.t = 2  # breaker cooled but Retry-After (5 s) has not passed
    assert ask(router).attempts == (("p", "retry_after"),)
    clock.t = 6
    assert ask(router).provider == "p"


def test_unit_a_429_on_the_half_open_probe_gives_the_probe_back():
    clock = Clock()
    p = Stub(down(), ProviderUnavailable("http_429"), res(), clock=clock)
    router = Router([entry("p", p)], breaker_threshold=1, breaker_cooldown_s=10, clock=clock)
    ask(router)  # opens
    clock.t = 11
    assert ask(router).reason == "http_429"  # the probe was busy, not broken
    assert ask(router).status == "found"  # another probe is allowed at once


def test_unit_bulkhead_caps_in_flight_calls_at_max_concurrency():
    gate = threading.Event()
    p = Stub(gate=gate, limits={"max_concurrency": 1})
    router = Router([entry("p", p), entry("f", Stub(res(ids=("f",))), "fallback")])
    first = []
    t = threading.Thread(target=lambda: first.append(ask(router)))
    t.start()
    while not p.calls:
        time.sleep(0.005)
    second = ask(router)  # p is full: the fallback takes it, p is not called again
    assert second.provider == "f" and second.attempts == (("p", "bulkhead_full"),)
    gate.set()
    t.join(5)
    assert first[0].provider == "p" and len(p.calls) == 1
    assert ask(router).provider == "p"  # the slot came back


def test_unit_bulkhead_slot_is_released_when_the_call_fails():
    p = Stub(RuntimeError("bug"), down(), res(), limits={"max_concurrency": 1})
    router = Router([entry("p", p)], breaker_threshold=10)
    with pytest.raises(RuntimeError):
        ask(router)
    ask(router)
    assert ask(router).status == "found"


def test_unit_bulkhead_does_not_limit_when_none_is_declared():
    assert ask(Router([entry("p", Stub())])).status == "found"


def test_unit_capabilities_are_refreshed_on_a_timer_and_kept_when_the_refresh_fails():
    clock = Clock()
    p = Registrable(clock=clock)
    router = Router([entry("p", p)], clock=clock, caps_refresh_s=100, caps_retry_s=5)
    ask(router)
    assert p.registered == 1
    clock.t = 50
    ask(router)
    assert p.registered == 1
    clock.t = 101
    p.registers = [down("timeout")]
    assert ask(router).status == "found" and p.registered == 2  # old capabilities still serve
    clock.t = 103
    ask(router)
    assert p.registered == 2  # retry timer
    clock.t = 107
    ask(router)
    assert p.registered == 3


def test_unit_a_refresh_that_finds_a_new_contract_major_closes_the_provider():
    clock = Clock()
    p = Registrable(clock=clock)
    router = Router([entry("p", p)], clock=clock, caps_refresh_s=100)
    ask(router)
    clock.t = 101
    p.registers = [ContractMismatch("major")]
    r = ask(router)
    assert r.status == "unavailable" and r.reason == "contract_mismatch" and len(p.calls) == 1


def test_unit_a_new_index_version_in_a_reply_refreshes_capabilities_before_the_next_call():
    p = Registrable(index_version="v1")
    p.default = {"provenance": "quotable", "supports": {}, "index_version": "v1"}
    router = Router([entry("p", p)])
    ask(router)  # registers; reply carries index_version "v1": no refresh
    ask(router)
    assert p.registered == 1
    p.outcomes = [Result("found", None, res().evidence, "v2", {"name": "p", "version": "1"})]
    ask(router)
    assert p.registered == 1
    ask(router)
    assert p.registered == 2  # the reply's v2 differed from the capabilities' v1


def test_unit_a_refresh_can_remove_support_for_a_field():
    clock = Clock()
    p = Registrable(clock=clock)
    p.default = {"provenance": "quotable", "supports": {"as_of": True}}
    router = Router([entry("p", p)], clock=clock, caps_refresh_s=100)
    assert ask(router, as_of="2025-01-01").status == "found"
    p.default = {"provenance": "quotable", "supports": {}}
    clock.t = 101
    assert ask(router, as_of="2025-01-01").reason == "unsupported_as_of"


def test_unit_one_traceparent_covers_every_attempt_and_every_shadow():
    p, f, s = Stub(down()), Stub(), Stub()
    router = Router([entry("p", p), entry("f", f, "fallback"), entry("s", s, "shadow")])
    ask(router)
    router.wait_shadows(5)
    tps = {x.calls[0]["traceparent"] for x in (p, f, s)}
    assert len(tps) == 1 and TRACEPARENT_RE.fullmatch(tps.pop())
    ask(router, traceparent="00-" + "a" * 32 + "-" + "b" * 16 + "-01", tracestate="k=v")
    assert p.calls[1]["traceparent"].startswith("00-" + "a" * 32)
    assert p.calls[1]["tracestate"] == "k=v"
    router.close()


def test_unit_breaker_release_gives_back_the_probe_only():
    clock = Clock()
    b = Breaker(1, 10, clock)
    b.failure()
    clock.t = 11
    assert b.allow() and not b.allow()
    b.release()
    assert b.allow() and b.state == "half_open"


def test_int_a_provider_that_is_down_at_boot_comes_up_later_without_a_restart(two):
    p, f = two
    p.caps_down = True
    clock = Clock()
    router = http_router(two, clock=clock, caps_retry_s=5)
    r = ask(router)
    assert r.provider == "second" and r.attempts == (("primary", "caps_unknown"),)
    p.caps_down = False
    assert ask(router).provider == "second"  # the timer has not run out
    clock.t = 6
    assert ask(router).provider == "primary" and p.caps_calls == 2


def test_int_a_config_error_falls_through_and_never_escapes(two):
    p, f = two
    p.mode = "reject_403"
    r = ask(http_router(two))
    assert r.provider == "second" and r.attempts == (("primary", "config_http_403"),)


def test_int_evidence_ids_carry_the_host_config_name(two):
    p, _ = two
    p.mode = "foreign_prefix"
    r = ask(http_router(two))
    assert [e["id"] for e in r.result.evidence] == ["primary:fake-fees@2026-01-01"]


def test_int_a_busy_provider_is_skipped_for_retry_after_and_its_breaker_stays_closed(two):
    p, f = two
    clock = Clock()
    p.mode = "429"
    router = http_router(two, clock=clock, breaker_threshold=1)
    assert ask(router).attempts == (("primary", "http_429"),)
    assert ask(router).attempts == (("primary", "retry_after"),) and p.calls == 1
    clock.t, p.mode = 2, "found"  # Retry-After was 1 s
    assert ask(router).provider == "primary"
