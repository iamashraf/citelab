"""One case per read-path defect: the rule holds with it off and breaks with it on."""

import hashlib
import time

import pytest

from fake.fake_cases import Case, check, flood, is_json, seed
from fake.fake_docs import ground

TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"


def _caps(e):
    return e.read.get("/v1/capabilities").json


def _evidence_hash_ok(e):
    seed(e)
    ev = ground(e.read).json["evidence"][0]
    return ev["sha256"] == hashlib.sha256(ev["text"].encode()).hexdigest()


def _ids(e):
    seed(e)
    return [x["id"] for x in ground(e.read).json["evidence"]]


def _unique(e):
    ids = _ids(e)
    return len(ids) == len(set(ids))


def _stable(e):
    first = _ids(e)
    return first == [x["id"] for x in ground(e.read).json["evidence"]]


def _took(e, **kw):
    start = time.monotonic()
    ground(e.read, **kw)
    return time.monotonic() - start


def _trace_logged(e):
    e.read.post(
        "/v1/ground",
        {"query": "x", "labels": ["a"], "deadline_ms": 5},
        headers={"traceparent": f"00-{TRACE}-00f067aa0ba902b7-01"},
    )
    return TRACE in e.log_path.read_text()


def _shed_has_retry_after(e):
    shed = [r for r in flood(lambda: ground(e.read), 3) if r.status == 429]
    assert shed
    return "retry-after" in shed[0].headers


def _shed_status(e):
    return next(r.status for r in flood(lambda: ground(e.read), 3) if r.status != 200)


def _long_query(e):
    seed(e)
    return ground(e.read, "late payment fee for credit cards at the bank").json["status"]


def _count_with_max_items(e, n):
    seed(e, n)
    return len(ground(e.read, max_items=n).json["evidence"])


CASES = {
    "unknown_field_rejected": Case(lambda e: ground(e.read, surprise=1).status, 200, 422),
    "narrowing_ignored": Case(lambda e: ground(e.read, as_of="2026-01-01").status, 422, 200),
    "max_items_rejected": Case(lambda e: ground(e.read, max_items=100).status, 200, 422),
    "max_items_not_clamped": Case(lambda e: _count_with_max_items(e, 7), 5, 7),
    "none_without_reason": Case(lambda e: "reason" in ground(e.read, "zzz qqq").json, True, False),
    "bad_contract_version": Case(lambda e: _caps(e)["contract"], "0.3", "v0.3"),
    "no_index_version": Case(lambda e: "index_version" in _caps(e), True, False),
    "sha_mismatch_evidence": Case(_evidence_hash_ok, True, False),
    "duplicate_evidence_ids": Case(_unique, True, False),
    "unstable_evidence_ids": Case(_stable, True, False),
    "long_query_found": Case(_long_query, "none", "found", {"max_query_chars": 30}),
    "notes_not_list": Case(
        lambda e: isinstance(ground(e.read).json.get("notes"), str), False, True
    ),
    "late_reply": Case(lambda e: _took(e, deadline_ms=100) > 0.3, False, True),
    "big_deadline_rejected": Case(lambda e: ground(e.read, deadline_ms=10**9).status, 200, 422),
    "no_trace_log": Case(_trace_logged, True, False),
    "shed_without_retry_after": Case(
        _shed_has_retry_after, True, False, {"service_delay_s": 0.4, "max_concurrency": 1}
    ),
    "shed_as_500": Case(_shed_status, 429, 500, {"service_delay_s": 0.4, "max_concurrency": 1}),
    "long_request_id": Case(lambda e: len(ground(e.read).json["request_id"]) > 128, False, True),
    "error_body_not_json": Case(
        lambda e: is_json(e.read.get("/v1/capabilities", token="x")), True, False
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_defect(make_env, tmp_path, name):
    check(make_env, tmp_path, name, CASES[name])
