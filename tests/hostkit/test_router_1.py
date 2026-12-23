import logging

import pytest
from router_support import CANARY, Clock, Stub, ask, down, entry, res

from citelab.hostkit.results import ProviderRejected
from citelab.hostkit.router import Breaker, Router


def test_unit_breaker_opens_at_the_threshold_and_blocks():
    b = Breaker(3, 10, Clock())
    for _ in range(2):
        b.failure()
        assert b.state == "closed" and b.allow()
    b.failure()
    assert b.state == "open" and not b.allow()


def test_unit_breaker_counts_consecutive_failures_only():
    b = Breaker(3, 10, Clock())
    for step in (b.failure, b.failure, b.success, b.failure, b.failure):
        step()
    assert b.state == "closed"


def test_unit_breaker_half_open_lets_exactly_one_probe_through():
    clock = Clock()
    b = Breaker(1, 10, clock)
    b.failure()
    clock.t = 9.99
    assert not b.allow()
    clock.t = 10
    assert b.allow() and b.state == "half_open"
    assert not b.allow()  # the probe is in flight


def test_unit_breaker_probe_success_closes_probe_failure_reopens_with_a_fresh_cooldown():
    clock = Clock()
    b = Breaker(1, 10, clock)
    b.failure()
    clock.t = 10
    assert b.allow()
    b.success()
    assert b.state == "closed" and b.allow()
    b.failure()
    clock.t = 20
    assert b.allow()
    b.failure()
    assert b.state == "open"
    clock.t = 29.9
    assert not b.allow()  # cooldown restarted at the failed probe
    clock.t = 30
    assert b.allow()


def test_edge_breaker_late_failures_do_not_extend_an_open_breaker():
    clock = Clock()
    b = Breaker(1, 10, clock)
    b.failure()
    clock.t = 5
    b.failure()  # a call that started before it opened
    clock.t = 10
    assert b.allow()


def test_edge_breaker_threshold_must_be_positive():
    with pytest.raises(ValueError):
        Breaker(0)


def test_unit_construction_rules():
    with pytest.raises(ValueError):
        Router([entry("a", Stub(), "fallback")])  # no primary
    with pytest.raises(ValueError):
        Router([entry("a", Stub()), entry("a", Stub(), "fallback")])  # duplicate name
    with pytest.raises(ValueError):
        Router([entry("a", Stub(), "boss")])
    with pytest.raises(ValueError):
        Router([])
    with pytest.raises(ValueError):  # ungrounded evidence is never released
        Router([entry("a", Stub(provenance="ungrounded"))])
    with pytest.raises(ValueError):
        Router([entry("a", Stub()), entry("b", Stub(provenance="ungrounded"), "fallback")])
    Router([entry("a", Stub()), entry("b", Stub(provenance="ungrounded"), "shadow")]).close()


def test_unit_construction_registers_clients_and_fails_closed():
    class Unregistered(Stub):
        def __init__(self, fail=None):
            super().__init__()
            self.capabilities, self.fail, self.registered = None, fail, 0

        def register(self, timeout_s=None):
            self.registered += 1
            if self.fail:
                raise self.fail
            self.capabilities = {"provenance": "quotable", "supports": {}}

    c = Unregistered(down("connect"))
    Router([entry("a", c)]).close()  # a provider that is down at boot does not stop the host
    assert c.registered == 0  # registration waits for the first call


def test_unit_primary_found_is_returned_and_cacheable():
    p, f = Stub(res()), Stub(res())
    r = ask(Router([entry("p", p), entry("f", f, "fallback")]))
    assert (r.status, r.provider, r.cacheable, r.attempts) == ("found", "p", True, ())
    assert f.calls == []


def test_unit_primary_none_is_final_and_never_falls_through():
    p, f = Stub(res("none", "not_in_corpus")), Stub(res())
    r = ask(Router([entry("p", p), entry("f", f, "fallback")]))
    assert r.status == "none" and r.result.evidence == () and r.provider == "p"
    assert f.calls == []


@pytest.mark.parametrize("why", ["deadline", "step_limit"])
def test_unit_a_transient_none_is_unavailable_and_falls_through_uncached(why):
    f = Stub(res(ids=("z",)))
    r = ask(Router([entry("p", Stub(res("none", why))), entry("f", f, "fallback")]))
    assert r.status == "found" and r.provider == "f" and r.attempts == (("p", why),)
    assert not r.cacheable


def test_unit_only_transient_nones_make_the_outcome_unavailable_not_none():
    r = ask(Router([entry("p", Stub(res("none", "deadline")))]))
    assert r.status == "unavailable" and r.reason == "deadline" and not r.cacheable


def test_unit_a_degraded_none_is_never_final():
    r = ask(Router([entry("p", Stub(res("none", "not_in_corpus", degraded=True))),
                    entry("f", Stub(), "fallback")]))  # fmt: skip
    assert r.status == "found" and r.attempts == (("p", "degraded"),)


def test_unit_an_unknown_reason_is_a_final_uncached_none():
    f = Stub()
    r = ask(Router([entry("p", Stub(res("none", "brand_new"))), entry("f", f, "fallback")]))
    assert r.status == "none" and r.provider == "p" and not r.cacheable and f.calls == []


def test_unit_unavailable_primary_falls_to_the_next_fallback_in_order():
    p, f1, f2 = Stub(down("timeout")), Stub(down("json")), Stub(res(ids=("z",)))
    r = ask(Router([entry("p", p), entry("f1", f1, "fallback"), entry("f2", f2, "fallback")]))
    assert r.status == "found" and r.provider == "f2"
    assert r.attempts == (("p", "timeout"), ("f1", "json"))
    assert not r.cacheable  # served by a fallback


def test_unit_a_fallback_none_is_final_too():
    f1 = Stub(res("none", "below_gate"))
    r = ask(
        Router(
            [entry("p", Stub(down())), entry("f1", f1, "fallback"), entry("f2", Stub(), "fallback")]
        )
    )
    assert r.status == "none" and r.provider == "f1"


def test_unit_all_unavailable_is_its_own_outcome_never_none():
    r = ask(
        Router([entry("p", Stub(down("timeout"))), entry("f", Stub(down("http_429")), "fallback")])
    )
    assert r.status == "unavailable" and r.result is None and r.provider is None
    assert r.reason == "http_429" and not r.cacheable
    assert r.attempts == (("p", "timeout"), ("f", "http_429"))


def test_unit_a_rejection_is_a_config_error_and_the_fallback_answers():
    records: list[logging.LogRecord] = []  # not caplog: the suite runs with -p no:logging

    class Collect(logging.Handler):
        def emit(self, record):
            records.append(record)

    handler = Collect()
    logging.getLogger("citelab.hostkit.router").addHandler(handler)
    try:
        f = Stub()
        router = Router([entry("p", Stub(ProviderRejected(401))), entry("f", f, "fallback")])
        r = ask(router)
    finally:
        logging.getLogger("citelab.hostkit.router").removeHandler(handler)
    assert r.status == "found" and r.provider == "f" and r.attempts == (("p", "config_http_401"),)
    assert any(x.levelname == "ERROR" and "401" in x.getMessage() for x in records)
    assert not any(CANARY in x.getMessage() for x in records)


def test_unit_a_rejection_with_no_fallback_is_unavailable_never_raised():
    r = ask(Router([entry("p", Stub(ProviderRejected(403)))]))
    assert r.status == "unavailable" and r.reason == "config_http_403"


def test_unit_a_degraded_result_is_not_cacheable():
    assert not ask(Router([entry("p", Stub(res(degraded=True)))])).cacheable


def test_unit_unexpected_client_error_propagates_and_counts_as_a_failure():
    p = Stub(RuntimeError("bug"))
    router = Router([entry("p", p)], breaker_threshold=1)
    with pytest.raises(RuntimeError):
        ask(router)
    assert ask(router).attempts == (("p", "breaker_open"),)


def test_unit_each_call_gets_the_remaining_deadline_less_a_reserve_for_the_fallback():
    clock = Clock()
    p = Stub(down("timeout"), clock=clock, cost=0.3)
    f = Stub(res(), clock=clock, cost=0.1)
    ask(Router([entry("p", p), entry("f", f, "fallback")], clock=clock), deadline_ms=1000)
    assert p.calls[0]["deadline_ms"] == 600 and f.calls[0]["deadline_ms"] == 700


def test_edge_no_fallback_is_called_once_the_deadline_is_spent():
    clock = Clock()
    p = Stub(down("timeout"), clock=clock, cost=1.0)
    f = Stub(res())
    r = ask(Router([entry("p", p), entry("f", f, "fallback")], clock=clock), deadline_ms=1000)
    assert r.status == "unavailable" and r.reason == "deadline" and f.calls == []


def test_edge_deadline_of_one_ms_reaches_the_primary_as_one():
    p = Stub(res())
    ask(Router([entry("p", p)]), deadline_ms=1)
    assert p.calls[0]["deadline_ms"] == 1


def test_edge_huge_deadline_passes_through():
    p = Stub(res())
    ask(Router([entry("p", p)]), deadline_ms=10**9)
    assert p.calls[0]["deadline_ms"] == 10**9


def test_unit_request_fields_reach_the_client():
    p = Stub(res())
    Router([entry("p", p)]).ground("q", ["public", "public"], 500, "2025-01-01", True, ["fees"], 3)
    kw = p.calls[0]
    assert (kw["query"], kw["as_of"], kw["include_superseded"], kw["tags"], kw["max_items"]) == (
        "q", "2025-01-01", True, ["fees"], 3,
    )  # fmt: skip
