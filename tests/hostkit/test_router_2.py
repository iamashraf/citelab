import threading

import pytest
from router_support import CANARY, Clock, Registrable, Stub, ask, down, entry, http_router, res

from citelab.hostkit.results import ContractMismatch, ProviderRejected
from citelab.hostkit.router import Router


def test_unit_scope_tags_pick_the_providers():
    cards, other = Stub(res(ids=("cards",))), Stub(res(ids=("other",)))
    router = Router([entry("cards", cards, scope={"cards"}), entry("other", other, scope=())])
    assert ask(router, tags=["cards"]).provider == "cards"  # first primary in order
    assert ask(router).provider == "other"  # untagged: only unscoped providers
    assert ask(router, tags=["loans"]).provider == "other"


def test_edge_nothing_in_scope_is_unavailable_not_none():
    router = Router([entry("cards", Stub(), scope={"cards"})])
    r = ask(router, tags=["loans"])
    assert r.status == "unavailable" and r.reason == "no_provider"


def test_edge_duplicate_labels_reach_the_client_unchanged_for_it_to_normalise():
    p = Stub(res())
    Router([entry("p", p)]).ground("q", ["public", "public"], 500)
    assert p.calls[0]["labels"] == ["public", "public"]


def test_unit_open_breaker_skips_the_provider_and_a_probe_closes_it():
    clock = Clock()
    p = Stub(down(), down(), res(), res())
    f = Stub(res(ids=("f",)))
    router = Router([entry("p", p), entry("f", f, "fallback")], breaker_threshold=2,
                    breaker_cooldown_s=30, clock=clock)  # fmt: skip
    ask(router), ask(router)
    assert len(p.calls) == 2
    r = ask(router)
    assert len(p.calls) == 2 and r.provider == "f" and r.attempts == (("p", "breaker_open"),)
    clock.t = 31
    assert ask(router).provider == "p" and len(p.calls) == 3  # the probe
    assert ask(router).provider == "p"


def test_unit_all_breakers_open_is_unavailable_without_calling_anyone():
    p = Stub(down())
    router = Router([entry("p", p)], breaker_threshold=1)
    ask(router)
    r = ask(router)
    assert r.status == "unavailable" and r.reason == "breaker_open" and len(p.calls) == 1


def test_unit_a_rejection_counts_as_a_breaker_failure():
    p = Stub(*[ProviderRejected(401)] * 5)
    router = Router([entry("p", p)], breaker_threshold=2)
    for _ in range(3):
        ask(router)
    assert len(p.calls) == 2 and ask(router).reason == "breaker_open"


def test_unit_shadow_is_recorded_and_never_returned():
    p, s = Stub(res(ids=("real",))), Stub(res(ids=("shadow-1", "shadow-2")))
    router = Router([entry("p", p), entry("s", s, "shadow")])
    r = ask(router)
    assert router.wait_shadows(5)
    assert r.provider == "p" and [e["id"] for e in r.result.evidence] == ["p:real"]
    (rec,) = router.records
    assert (
        rec["provider"] == "s"
        and rec["status"] == "found"
        and rec["ids"] == ["s:shadow-1", "s:shadow-2"]
    )
    assert rec["reason"] is None and rec["latency_ms"] >= 0
    router.close()


def test_unit_shadow_record_has_no_query_text():
    s = Stub(
        res("none", "not_in_corpus"), down("timeout"), ProviderRejected(401), RuntimeError(CANARY)
    )  # the rejection is now an unavailable config_http_401
    router = Router([entry("p", Stub()), entry("s", s, "shadow")])
    for _ in range(4):
        ask(router)
        router.wait_shadows(5)
    assert CANARY not in repr(list(router.records))
    assert sorted(r["status"] for r in router.records) == [
        "error",
        "none",
        "unavailable",
        "unavailable",
    ]
    router.close()


def test_unit_a_blocked_shadow_never_delays_the_reply():
    gate = threading.Event()
    s = Stub(gate=gate)
    router = Router([entry("p", Stub()), entry("s", s, "shadow")])
    r = ask(router)  # returns while the shadow is still blocked
    assert r.status == "found" and not router.records
    assert not router.wait_shadows(0.05)
    gate.set()
    assert router.wait_shadows(5) and len(router.records) == 1
    router.close()


def test_unit_shadow_failure_never_changes_the_reply():
    router = Router([entry("p", Stub(res(), res())), entry("s", Stub(RuntimeError("x")), "shadow")])
    assert ask(router).status == "found"
    router.wait_shadows(5)
    assert ask(router).status == "found"
    router.close()


def test_edge_shadow_pool_full_drops_silently():
    gate = threading.Event()
    s = Stub(gate=gate)
    router = Router([entry("p", Stub()), entry("s", s, "shadow")], shadow_slots=1)
    first, second, third = ask(router), ask(router), ask(router)
    assert [r.status for r in (first, second, third)] == ["found"] * 3
    assert router.shadow_dropped == 2 and len(s.calls) <= 1
    gate.set()
    assert router.wait_shadows(5) and len(router.records) == 1
    assert ask(router).status == "found"  # a freed slot takes the next shadow
    assert router.wait_shadows(5) and len(router.records) == 2
    router.close()


def test_unit_shadow_gets_the_full_deadline_and_its_own_breaker():
    s = Stub(down(), down())
    router = Router([entry("p", Stub()), entry("s", s, "shadow")], breaker_threshold=2)
    for _ in range(3):
        ask(router, deadline_ms=700)
        router.wait_shadows(5)
    assert [c["deadline_ms"] for c in s.calls] == [700, 700]
    assert [r["reason"] for r in router.records] == ["http_503", "http_503", "breaker_open"]
    router.close()


def test_unit_closed_router_still_replies():
    router = Router([entry("p", Stub()), entry("s", Stub(), "shadow")])
    router.close()
    assert ask(router).status == "found"


@pytest.mark.parametrize(
    "mode",
    ["5xx", "429", "malformed", "empty_body", "oversize", "wrong_label", "unlabelled",
     "sha_mismatch", "bad_status", "found_no_evidence", "reject_401", "reject_422", "reject_403",
     "transient_none", "degraded_none", "duplicate_ids", "bad_id", "retry_after_503"],
)  # fmt: skip
def test_int_every_fault_falls_through_to_the_fallback(two, mode):
    p, f = two
    p.mode, p.delay = mode, 2.0
    r = ask(http_router(two))
    assert r.status == "found" and r.provider == "second" and r.attempts[0][0] == "primary"
    assert f.calls == 1


def test_int_primary_none_over_http_never_reaches_the_fallback(two):
    p, f = two
    p.mode = "none"
    r = ask(http_router(two))
    assert r.status == "none" and f.calls == 0


def test_int_unavailable_is_not_none_when_both_are_down(two):
    p, f = two
    p.mode = f.mode = "5xx"
    r = ask(http_router(two))
    assert r.status == "unavailable" and r.result is None


def test_int_wrong_label_evidence_never_leaves_the_router(two):
    p, f = two
    p.mode = f.mode = "wrong_label"
    r = ask(http_router(two))
    assert r.status == "unavailable" and r.result is None


def test_int_a_provider_on_another_contract_major_is_unavailable_for_that_provider_only(two):
    p, f = two
    p.contract = "1.0"
    r = ask(http_router(two))
    assert r.status == "found" and r.provider == "second"
    assert r.attempts == (("primary", "contract_mismatch"),)


def test_unit_a_provider_with_no_capabilities_is_unavailable_with_a_retry_timer():
    clock = Clock()
    p = Registrable(down("connect"), clock=clock)
    router = Router([entry("p", p), entry("f", Stub(res(ids=("f",))), "fallback")], clock=clock,
                    caps_retry_s=5)  # fmt: skip
    r = ask(router)
    assert r.provider == "f" and r.attempts == (("p", "caps_unknown"),) and p.registered == 1
    ask(router)
    assert p.registered == 1  # the timer holds: no register on every call
    clock.t = 6
    r = ask(router)
    assert r.provider == "p" and p.registered == 2 and r.attempts == ()


def test_unit_the_first_call_registers_and_a_contract_mismatch_is_fail_closed_for_it_alone():
    clock = Clock()
    bad = Registrable(ContractMismatch("major"), clock=clock)
    router = Router([entry("p", bad), entry("f", Stub(), "fallback")], clock=clock)
    r = ask(router)
    assert r.provider == "f" and r.attempts == (("p", "contract_mismatch"),) and bad.calls == []


def test_unit_a_late_ungrounded_provider_is_refused_when_it_registers():
    p = Registrable({"provenance": "ungrounded", "supports": {}})
    r = ask(Router([entry("p", p), entry("f", Stub(), "fallback")]))
    assert r.attempts == (("p", "provenance"),) and p.calls == []


def test_unit_register_gets_no_more_than_the_time_left():
    seen = []

    class Spy(Registrable):
        def register(self, timeout_s=None):
            seen.append(timeout_s)
            return super().register(timeout_s)

    ask(Router([entry("p", Spy())]), deadline_ms=700)
    assert seen == [0.7]


def test_unit_provider_names_are_the_id_namespace_and_must_fit_it():
    for bad in ("Upper", "1a", "has space", "a:b", "x" * 33, ""):
        with pytest.raises(ValueError):
            Router([entry(bad, Stub())])
    Router([entry("a" + "x" * 31, Stub())]).close()
