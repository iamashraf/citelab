import datetime
import time

import pytest
from client_support import PUBLIC, TOKEN, Drip, body, client, ground, none, reason

from citelab.hostkit.client import GroundClient
from citelab.hostkit.fakes import evidence
from citelab.hostkit.results import ContractMismatch, ProviderRejected, ProviderUnavailable
from citelab.hostkit.wire import parse_response


def test_int_undeclared_tags_are_not_sent_once_capabilities_are_known(fake):
    c = client(fake)
    c.capabilities = {"tags": ["fees"]}
    ground(c, tags=["fees", "loans"])
    c.capabilities = {"tags": []}
    ground(c, tags=["fees"])
    c.capabilities = {}  # no declared tags at all
    ground(c, tags=["fees"])
    assert fake.requests[0]["tags"] == ["fees"]
    assert "tags" not in fake.requests[1] and "tags" not in fake.requests[2]


def test_int_optional_fields_are_sent_only_when_set(fake):
    ground(client(fake), as_of=datetime.date(2025, 6, 1), include_superseded=True, tags=["fees"])
    r = fake.requests[0]
    assert r["as_of"] == "2025-06-01" and r["include_superseded"] is True and r["tags"] == ["fees"]


@pytest.mark.parametrize(
    "mode, why",
    [
        ("5xx", "http_503"), ("429", "http_429"), ("malformed", "json"), ("empty_body", "json"),
        ("oversize", "oversize"), ("oversize_nolength", "oversize"), ("bad_status", "schema"),
        ("found_no_evidence", "schema"), ("sha_mismatch", "sha256"),
        ("wrong_label", "labels"), ("unlabelled", "labels"),
    ],
)  # fmt: skip
def test_int_every_fault_is_unavailable_never_none_or_evidence(fake, mode, why):
    fake.mode = mode
    assert reason(lambda: ground(client(fake))) == why


def test_int_slow_provider_times_out(fake):
    fake.mode, fake.delay = "slow", 2.0
    assert reason(lambda: ground(client(fake), deadline_ms=200)) == "timeout"


def test_int_provider_slower_than_the_deadline_does_not_hold_the_host(fake):
    fake.mode, fake.delay = "slow", 2.0
    start = time.monotonic()
    assert reason(lambda: ground(client(fake, timeout_s=30), deadline_ms=100)) == "timeout"
    assert time.monotonic() - start < 1.5  # deadline plus grace, not the 30 s cap


def test_edge_deadline_of_one_ms_is_sent_as_one(fake):
    assert ground(client(fake), deadline_ms=1).status == "found"
    assert fake.requests[0]["deadline_ms"] == 1


def test_edge_huge_deadline_is_sent_and_waits_no_longer_than_the_provider_max(fake):
    fake.mode, fake.delay, fake.limits = "slow", 2.0, {"max_deadline_ms": 300}
    c = client(fake, timeout_s=0.2)
    c.register()
    start = time.monotonic()
    assert reason(lambda: ground(c, deadline_ms=10**9)) == "timeout"
    assert fake.requests[0]["deadline_ms"] == 10**9 and time.monotonic() - start < 1.5


def test_int_bad_token_and_invalid_request_are_rejected_not_unavailable(fake):
    with pytest.raises(ProviderRejected) as err:
        ground(client(fake, token="wrong"))
    assert err.value.status == 401
    fake.mode = "reject_422"
    with pytest.raises(ProviderRejected) as err:
        ground(client(fake))
    assert err.value.status == 422 and "fee" not in str(err.value)


def test_int_missing_token_is_rejected(fake):
    with pytest.raises(ProviderRejected):
        ground(client(fake, token=None))


def test_int_a_degraded_reply_is_marked_not_cacheable(fake):
    fake.mode = "degraded"
    got = ground(client(fake))
    assert got.status == "found" and got.degraded and not got.cacheable


def test_int_refused_connection_is_retried_once_then_unavailable(fake):
    fake.stop()
    c = client(fake)
    real, sends = c._send, []

    def counted(*args):  # positional: extra headers too
        sends.append(1)
        return real(*args)

    c._send = counted
    assert reason(lambda: ground(c)) == "connect"
    assert len(sends) == 2


def test_int_5xx_is_not_retried(fake):
    fake.mode = "5xx"
    reason(lambda: ground(client(fake)))
    assert fake.calls == 1


def test_int_register_reads_capabilities(fake):
    c = client(fake)
    assert c.capabilities is None and c.register()["provenance"] == "quotable"
    assert c.capabilities is not None
    assert c.capabilities["contract"] == "0.2" and c.capabilities["index_version"] == "fake-1"


def test_int_register_fails_closed_on_another_major_and_on_a_bad_token(fake):
    fake.contract = "1.0"
    c = client(fake)
    with pytest.raises(ContractMismatch):
        c.register()
    assert c.capabilities is None
    with pytest.raises(ProviderRejected):
        client(fake, token="wrong").register()


def test_int_register_on_a_dead_provider_is_unavailable(fake):
    fake.stop()
    with pytest.raises(ProviderUnavailable):
        client(fake).register()


@pytest.mark.parametrize("deadline_ms", [300, 1000])
def test_int_slow_drip_server_fails_within_the_deadline(deadline_ms):
    with Drip() as drip:
        start = time.monotonic()
        # the client cap is far above the deadline: only the wall clock can stop the drip
        assert reason(lambda: GroundClient(drip.url, TOKEN, timeout_s=30).ground(
            "q", ["public"], deadline_ms)) == "timeout"  # fmt: skip
        assert time.monotonic() - start < deadline_ms / 1000 + 1.0  # far below the 30 s cap


def test_int_slow_drip_on_register_is_bounded_by_the_client_cap():
    with Drip() as drip:
        start = time.monotonic()
        with pytest.raises(ProviderUnavailable) as err:
            GroundClient(drip.url, TOKEN, timeout_s=0.3).register()
        assert err.value.reason == "timeout" and time.monotonic() - start < 3.0


def test_int_fast_server_is_unaffected_by_the_deadline(fake):
    start = time.monotonic()
    assert ground(client(fake), deadline_ms=2000).status == "found"
    assert time.monotonic() - start < 2.0  # the 2 s deadline, not a hang


def test_int_max_items_is_sent_when_given_and_absent_otherwise(fake):
    ground(client(fake), max_items=3)
    ground(client(fake))
    assert fake.requests[0]["max_items"] == 3 and "max_items" not in fake.requests[1]


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, "2"])
def test_edge_bad_max_items_is_refused_before_any_request(fake, bad):
    with pytest.raises(ValueError):
        ground(client(fake), max_items=bad)
    assert fake.calls == 0


def test_unit_unknown_reason_is_a_final_none_that_is_never_cached():
    got = parse_response(none(reason="rate_limited"), PUBLIC, False)
    assert got.status == "none" and got.reason == "rate_limited"
    assert not got.cacheable and not got.transient


@pytest.mark.parametrize("reason", ["deadline", "step_limit"])
def test_unit_transient_none_is_marked_for_fall_through(reason):
    got = parse_response(none(reason=reason), PUBLIC, False)
    assert got.transient and not got.cacheable


def test_unit_degraded_none_is_transient_but_a_degraded_found_is_not():
    assert parse_response(none(degraded=True), PUBLIC, False).transient
    assert not parse_response(body(degraded=True), PUBLIC, False).transient
    assert not parse_response(none(), PUBLIC, False).transient


def test_unit_final_reasons_are_cacheable_and_unknown_reply_fields_are_ignored():
    for why in ("not_in_corpus", "below_gate", "refused", "unanchored", "input_too_long"):
        assert parse_response(none(reason=why), PUBLIC, False).cacheable
    got = parse_response(body(notes=["rerank_skipped"], future=1, request_id="r-1"), PUBLIC, False)
    assert got.status == "found" and got.request_id == "r-1"
    assert parse_response(body(request_id=7), PUBLIC, False).request_id is None


@pytest.mark.parametrize(
    "bad", ["", "x", "Upper:a", "1a:b", "a:", "a:b c", "a:" + "x" * 201, "a" * 33 + ":b", "a:b\n"]
)
def test_unit_evidence_id_must_match_the_namespace_pattern(bad):
    item = {**evidence("The fee is £12.", ["public"]), "id": bad}
    assert reason(lambda: parse_response(body(evidence=[item]), PUBLIC, False)) in ("id", "schema")


def test_edge_evidence_id_at_the_pattern_limits_is_accepted():
    item = {**evidence("The fee is £12.", ["public"]), "id": "a:" + "x" * 200}
    assert parse_response(body(evidence=[item]), PUBLIC, False).status == "found"


@pytest.mark.parametrize("status", [429, 503])
def test_unit_retry_after_is_kept_on_429_and_503(status):
    with pytest.raises(ProviderUnavailable) as err:
        GroundClient("http://x", None)._checked(status, b"", 3)
    assert err.value.reason == f"http_{status}" and err.value.retry_after_s == 3


def test_unit_retry_after_ms_in_the_error_body_is_read_and_the_larger_wins():
    c = GroundClient("http://x", None)
    for raw, header, want in [
        (b'{"error":"busy","retry_after_ms":2500}', None, 2.5),
        (b'{"error":"busy","retry_after_ms":2500}', 4, 4),
        (b'{"error":"busy","retry_after_ms":9999999}', None, 60),
        (b'{"error":"busy","retry_after_ms":-1}', None, None),
        (b'{"error":"busy","retry_after_ms":"soon"}', None, None),
        (b"not json", None, None),
        (b"[1]", None, None),
        (b"", 5, 5),
    ]:
        with pytest.raises(ProviderUnavailable) as err:
            c._checked(429, raw, header)
        assert err.value.retry_after_s == want, raw


def test_unit_other_errors_carry_no_retry_after():
    with pytest.raises(ProviderUnavailable) as err:
        GroundClient("http://x", None)._checked(500, b'{"retry_after_ms":1000}', None)
    assert err.value.retry_after_s is None
