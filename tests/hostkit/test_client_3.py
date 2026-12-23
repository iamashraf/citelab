import json
import re

import pytest
from client_support import CAPS, TP, Scripted, body, client, ground, reason

from citelab.hostkit.results import ContractMismatch, ProviderRejected, ProviderUnavailable
from citelab.hostkit.wire import TRACEPARENT_RE


def test_unit_max_items_is_clamped_to_the_declared_limit():
    c = Scripted([body(), body(), body(), body()])
    c.capabilities = {**CAPS, "limits": {"max_items": 3}}
    c.ground("q", ["public"], 1000, max_items=8)
    c.ground("q", ["public"], 1000, max_items=2)
    c.ground("q", ["public"], 1000)
    c.capabilities = {**CAPS, "limits": {}}
    c.ground("q", ["public"], 1000, max_items=8)
    sent = [json.loads(b).get("max_items") for b in c.bodies]
    assert sent == [3, 2, None, 8]


def test_unit_a_traceparent_is_sent_and_a_fresh_one_is_made_when_absent():
    c = Scripted([body(), body(), body()])
    c.ground("q", ["public"], 1000)
    c.ground("q", ["public"], 1000, traceparent=TP, tracestate="a=b")
    c.ground("q", ["public"], 1000)
    first, second, third = c.extra
    assert re.fullmatch(r"00-[0-9a-f]{32}-[0-9a-f]{16}-01", first["traceparent"])
    assert second == {"traceparent": TP, "tracestate": "a=b"}
    assert "tracestate" not in first and third["traceparent"] != first["traceparent"]


@pytest.mark.parametrize(
    "kw",
    [{"traceparent": "garbage"}, {"traceparent": TP + "\r\nX: y"}, {"tracestate": "a=b\r\nX: y"},
     {"tracestate": ""}, {"tracestate": "x" * 513}],
)  # fmt: skip
def test_edge_a_bad_trace_header_fails_before_any_request(kw):
    c = Scripted([body()])
    with pytest.raises(ValueError):
        c.ground("q", ["public"], 1000, **kw)
    assert c.sent == []


def test_int_traceparent_reaches_the_provider(fake):
    ground(client(fake), traceparent=TP)
    ground(client(fake))
    assert fake.headers[0]["traceparent"] == TP
    assert TRACEPARENT_RE.fullmatch(fake.headers[1]["traceparent"])


def test_int_max_items_is_clamped_by_the_declared_limit(fake):
    c = client(fake)
    c.register()
    ground(c, max_items=50)
    assert fake.requests[0]["max_items"] == 5


@pytest.mark.parametrize("mode, want", [("5xx", None), ("retry_after_503", 2), ("429", 1),
                                        ("retry_after_body", 2.5)])  # fmt: skip
def test_int_retry_after_travels_from_the_provider(fake, mode, want):
    fake.mode = mode
    with pytest.raises(ProviderUnavailable) as err:
        ground(client(fake))
    assert err.value.retry_after_s == want


def test_int_other_4xx_is_a_config_error_for_the_router(fake):
    fake.mode = "reject_403"
    with pytest.raises(ProviderRejected) as err:
        ground(client(fake))
    assert err.value.status == 403


def test_int_unknown_reason_and_transient_none_over_http(fake):
    fake.mode = "unknown_reason"
    got = ground(client(fake))
    assert got.status == "none" and not got.cacheable and not got.transient
    fake.mode = "transient_none"
    got = ground(client(fake))
    assert got.transient and not got.cacheable


@pytest.mark.parametrize("mode", ["bad_id"])
def test_int_a_bad_evidence_id_is_unavailable(fake, mode):
    fake.mode = mode
    assert reason(lambda: ground(client(fake))) == "id"


def test_int_register_refuses_a_provider_without_index_version_or_supports(fake):
    fake.index_version, fake.supports = "", {}
    with pytest.raises(ContractMismatch):
        client(fake).register()
    fake.index_version, fake.supports = "v1", []
    with pytest.raises(ContractMismatch):
        client(fake).register()
