import hashlib
import json
import ssl

import pytest
from client_support import CAPS, PUBLIC, TOKEN, Scripted, body, client, good, ground, none, reason

from citelab.hostkit.client import GroundClient, _ConnectError
from citelab.hostkit.fakes import evidence
from citelab.hostkit.results import ContractMismatch, ProviderRejected, ProviderUnavailable
from citelab.hostkit.wire import parse_capabilities, parse_response


def test_unit_parse_found_and_none():
    got = parse_response(body(), PUBLIC, False)
    assert got.status == "found" and got.evidence[0]["id"] == "fake:fake-fees@2026-01-01"
    assert got.cacheable and not got.degraded
    gone = parse_response(none(), PUBLIC, False)
    assert gone.status == "none" and gone.reason == "not_in_corpus" and gone.evidence == ()


@pytest.mark.parametrize(
    "mutate",
    [
        lambda b: b.update(status="maybe"),
        lambda b: b.pop("status"),
        lambda b: b.pop("provider"),
        lambda b: b.update(provider={"name": "p"}),
        lambda b: b.pop("index_version"),
        lambda b: b.update(index_version=3),
        lambda b: b.pop("evidence"),
        lambda b: b.update(evidence="x"),
        lambda b: b.update(evidence=[]),  # found with nothing to quote
        lambda b: b.update(evidence=["x"]),
        lambda b: b.update(degraded="yes"),
        lambda b: b.update(low_confidence=1),
        lambda b: b.update(reason=7),
        lambda b: b["evidence"][0].update(id="Not A Valid Id"),
        lambda b: b["evidence"][0].update(id="nocolon"),
        lambda b: b.update(status="none", evidence=[]),  # none without a reason
        lambda b: b.update(status="none", reason="not_in_corpus"),  # none that carries evidence
        lambda b: b["evidence"][0].pop("text"),
        lambda b: b["evidence"][0].update(text=""),
        lambda b: b["evidence"][0].update(id=""),
        lambda b: b["evidence"][0].pop("document_id"),
        lambda b: b["evidence"][0].update(labels="public"),
        lambda b: b["evidence"][0].update(labels=[1]),
        lambda b: b["evidence"][0].update(score=True),
        lambda b: b["evidence"][0].update(superseded_by=3),
        lambda b: b["evidence"][0].update(tags="x"),
        lambda b: b["evidence"][0].update(sha256="0" * 64),
        lambda b: b["evidence"][0].update(text="The fee is £13."),  # text changed, sha kept
    ],
)
def test_unit_schema_violations_are_unavailable(mutate):
    b = good()
    mutate(b)
    with pytest.raises(ProviderUnavailable):
        parse_response(json.dumps(b).encode(), PUBLIC, False)


@pytest.mark.parametrize(
    "raw", [b"", b"null", b"[]", b"42", b'"x"', b"{", b"\xff\xfe", b"[" * 100000]
)
def test_edge_unparseable_bodies_are_unavailable(raw):
    assert reason(lambda: parse_response(raw, PUBLIC, False)) in ("json", "schema")


def test_edge_lone_surrogate_in_text_is_unavailable_not_a_crash():
    b = good()
    b["evidence"][0]["text"] = "bad " + chr(0xD800) + " text"
    assert reason(lambda: parse_response(json.dumps(b).encode(), PUBLIC, False)) == "schema"


def test_edge_unicode_evidence_verifies_by_utf8_sha():
    text = "Gebühr £12 – 手数料 ✓ e" + chr(0x301) + " 🙂"
    b = good(evidence=[evidence(text, ["public"])])
    got = parse_response(json.dumps(b, ensure_ascii=False).encode(), PUBLIC, False)
    assert got.evidence[0]["text"] == text
    assert got.evidence[0]["sha256"] == hashlib.sha256(text.encode()).hexdigest()


def test_edge_uppercase_sha_hex_is_accepted():
    b = good()
    b["evidence"][0]["sha256"] = b["evidence"][0]["sha256"].upper()
    assert parse_response(json.dumps(b).encode(), PUBLIC, False).status == "found"


def test_edge_empty_evidence_is_fine_for_none_only():
    assert parse_response(none(), PUBLIC, False).evidence == ()
    assert reason(lambda: parse_response(body(evidence=[]), PUBLIC, False)) == "schema"


@pytest.mark.parametrize(
    "labels, allowed",
    [
        (["verified"], PUBLIC),  # another document's label
        (["public", "verified"], PUBLIC),  # ALL labels must be allowed
        ([], PUBLIC),  # unlabelled is visible to nobody
        (["Public"], PUBLIC),  # labels are exact
        (["public"], set()),
    ],
)
def test_unit_evidence_outside_the_requested_labels_is_refused(labels, allowed):
    b = good(evidence=[evidence("x y", labels)])
    assert reason(lambda: parse_response(json.dumps(b).encode(), allowed, False)) == "labels"


def test_unit_all_labels_inside_the_request_pass():
    b = good(evidence=[evidence("x y", ["public", "verified"])])
    assert parse_response(json.dumps(b).encode(), {"public", "verified", "x"}, False)


def test_unit_superseded_evidence_only_when_the_host_asked():
    item = {**evidence("old fee £10", ["public"]), "superseded_by": "fees-cards"}
    raw = json.dumps(good(evidence=[item])).encode()
    assert reason(lambda: parse_response(raw, PUBLIC, False)) == "currency"
    assert parse_response(raw, PUBLIC, True).status == "found"


def test_unit_degraded_and_transient_results_are_not_cacheable():
    assert not parse_response(body(degraded=True), PUBLIC, False).cacheable
    assert not parse_response(none(reason="deadline"), PUBLIC, False).cacheable
    assert not parse_response(none(reason="step_limit"), PUBLIC, False).cacheable
    assert parse_response(none(reason="below_gate"), PUBLIC, False).cacheable


@pytest.mark.parametrize(
    "caps",
    [
        {**CAPS, "contract": "1.0"}, {**CAPS, "contract": "1"}, {**CAPS, "contract": "v0.1"},
        {**CAPS, "contract": 0.1}, {k: v for k, v in CAPS.items() if k != "contract"},
        {**CAPS, "provenance": "maybe"}, {**CAPS, "labels": "public"}, {**CAPS, "limits": []},
        {**CAPS, "provider": None}, [], None, {**CAPS, "contract": "0.2.1"},
        {k: v for k, v in CAPS.items() if k != "index_version"}, {**CAPS, "index_version": ""},
        {k: v for k, v in CAPS.items() if k != "supports"}, {**CAPS, "supports": []},
    ],
)  # fmt: skip
def test_unit_capabilities_fail_closed(caps):
    with pytest.raises(ContractMismatch):
        parse_capabilities(json.dumps(caps).encode())


def test_unit_capabilities_accept_a_later_minor_and_ungrounded():
    assert parse_capabilities(json.dumps({**CAPS, "contract": "0.9"}).encode())["contract"] == "0.9"
    assert parse_capabilities(json.dumps({**CAPS, "provenance": "ungrounded"}).encode())
    with pytest.raises(ContractMismatch):
        parse_capabilities(b"not json")


@pytest.mark.parametrize(
    "args",
    [
        ("", ["public"], 1000), ("  \n", ["public"], 1000), (None, ["public"], 1000),
        ("q", [], 1000), ("q", None, 1000), ("q", [""], 1000), ("q", [1], 1000),
        ("q", ["public"], 0), ("q", ["public"], -5), ("q", ["public"], True),
        ("q", ["public"], 1.5), ("q", ["public"], "1000"), ("q", ["public"], None),
    ],
)  # fmt: skip
def test_unit_bad_arguments_fail_before_any_network_call(args):
    c = GroundClient("http://127.0.0.1:9", TOKEN)
    c._send = lambda *a: pytest.fail("no call may be made")  # type: ignore[method-assign]
    with pytest.raises(ValueError):
        c.ground(*args)


@pytest.mark.parametrize("url", ["ftp://x", "127.0.0.1:80", "http://", "", "file:///etc/passwd"])
def test_unit_url_must_be_http(url):
    with pytest.raises(ValueError):
        GroundClient(url, TOKEN)


@pytest.mark.parametrize("status", [404, 413, 415, 400, 403])
def test_unit_other_4xx_is_a_host_bug(status):
    with pytest.raises(ProviderRejected):
        GroundClient("http://x", None)._checked(status, b"")


@pytest.mark.parametrize("status", [408, 429, 500, 503, 302, 204, 100])
def test_unit_other_statuses_are_outages(status):
    with pytest.raises(ProviderUnavailable):
        GroundClient("http://x", None)._checked(status, b"")


def test_unit_one_retry_on_connect_error_with_the_remaining_deadline():
    c = Scripted([_ConnectError(), body()], step=0.1)
    assert c.ground("q", ["public"], 1000).status == "found"
    assert len(c.sent) == 2 and c.sent[1][0] < c.sent[0][0]


def test_unit_no_retry_when_the_deadline_is_spent():
    c = Scripted([_ConnectError(), body()], step=2.0)
    assert reason(lambda: c.ground("q", ["public"], 1000)) == "deadline"
    assert len(c.sent) == 1


def test_unit_retry_budget_is_one():
    c = Scripted([_ConnectError(), _ConnectError(), body()])
    assert reason(lambda: c.ground("q", ["public"], 1000)) == "connect"
    assert len(c.sent) == 2


@pytest.mark.parametrize("why", ["timeout", "transport", "oversize"])
def test_unit_only_a_connect_error_is_retried(why):
    c = Scripted([ProviderUnavailable(why), body()])
    assert reason(lambda: c.ground("q", ["public"], 1000)) == why
    assert len(c.sent) == 1


def test_unit_socket_timeout_comes_from_the_deadline_not_the_client_cap():
    c = Scripted([body(), body()])
    c.timeout_s = 0.05
    c.ground("q", ["public"], 100)
    c.ground("q", ["public"], 60_000)
    assert c.sent[0][1] == pytest.approx(0.2) and c.sent[1][1] == pytest.approx(60.1)


def test_unit_socket_timeout_is_bounded_by_the_providers_max_deadline():
    c = Scripted([body()])
    c.capabilities = {**CAPS, "limits": {"max_deadline_ms": 2000}}
    c.ground("q", ["public"], 60_000)
    assert c.sent[0][0] == 60_000 and c.sent[0][1] == pytest.approx(2.1)


def test_int_found_and_none_over_http(fake):
    got = ground(client(fake))
    assert got.status == "found" and got.evidence[0]["text"] == "The late fee is £12."
    fake.mode = "none"
    assert ground(client(fake)).status == "none"


def test_int_request_is_minimal_sorted_and_deduplicated(fake):
    ground(client(fake), labels=["verified", "public", "public", "verified"], deadline_ms=1234)
    assert fake.requests == [
        {"query": "late fee?", "labels": ["public", "verified"], "deadline_ms": 1234}
    ]


def test_https_needs_a_tls_context_with_tls_13_as_the_minimum():
    with pytest.raises(ValueError, match="TLS 1.3"):
        GroundClient("https://127.0.0.1:9", None)
    weak = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    weak.minimum_version = ssl.TLSVersion.TLSv1_2
    with pytest.raises(ValueError, match="TLS 1.3"):
        GroundClient("https://127.0.0.1:9", None, ssl_context=weak)
    strong = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    strong.minimum_version = ssl.TLSVersion.TLSv1_3
    assert GroundClient("https://127.0.0.1:9", None, ssl_context=strong).ssl_context is strong


def test_a_tls_context_with_an_http_url_is_refused():
    with pytest.raises(ValueError, match="https"):
        GroundClient(
            "http://127.0.0.1:9", None, ssl_context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        )
