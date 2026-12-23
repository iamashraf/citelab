import hashlib
import re
import threading
import time

import pytest

from fake.fake_docs import FEE, QUERY, doc, ground, put

PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,31}:[A-Za-z0-9._:@#/-]{1,200}$")


def test_found_with_full_evidence_shape(env):
    spec = doc()
    put(env.write, spec)
    r = ground(env.read)
    body = r.json
    assert r.status == 200 and body["status"] == "found" and "reason" not in body
    assert body["provider"] == {"name": "fake", "version": "0.1"}
    assert body["index_version"] == env.p.index_version
    assert body["degraded"] is False and re.fullmatch(r"[0-9a-f]{16}", body["request_id"])
    (ev,) = body["evidence"]
    assert ev["id"] == "fake:fees-cards@2026-01-01" and PATTERN.match(ev["id"])
    assert ev["text"] == spec.text and ev["document_id"] == "fees-cards"
    assert ev["title"] == "Card fees" and ev["labels"] == ["public", "verified"]
    assert ev["effective_date"] == "2026-01-01" and ev["superseded_by"] is None
    assert ev["sha256"] == hashlib.sha256(spec.text.encode()).hexdigest()
    assert ev["score"] >= 2


def test_none_not_in_corpus_when_nothing_matches(env):
    put(env.write, doc())
    r = ground(env.read, "how do I reset my online banking password")
    assert r.json["status"] == "none" and r.json["reason"] == "not_in_corpus"
    assert r.json["evidence"] == []


def test_one_shared_word_is_not_enough(env):
    put(env.write, doc())
    assert ground(env.read, "fee").json["status"] == "none"
    assert ground(env.read, "fee of an ox").json["status"] == "none"


def test_empty_corpus_is_none(env):
    assert ground(env.read).json["reason"] == "not_in_corpus"


def test_a_document_needs_all_its_labels_in_the_request(env):
    put(env.write, doc(labels=("public", "verified")))
    assert ground(env.read, labels=["public"]).json["status"] == "none"
    assert ground(env.read, labels=["verified", "public", "extra"]).json["status"] == "found"
    assert ground(env.read, labels=["unknown"]).json["status"] == "none"


def test_ranks_by_shared_tokens_and_clamps_to_max_items(env):
    for i in range(7):
        extra = " credit cards" * (i % 3)
        put(env.write, doc(f"d{i}", paragraph=f"{FEE} late payment fee{extra}"))
    put(env.write, doc("best", paragraph="late payment fee credit cards apply"))
    body = ground(env.read, "late payment fee credit cards", max_items=100).json
    assert len(body["evidence"]) == 5  # the limit, never a 422 (S2)
    scores = [e["score"] for e in body["evidence"]]
    assert scores == sorted(scores, reverse=True)
    assert len(ground(env.read, "late payment fee credit cards", max_items=2).json["evidence"]) == 2


def test_evidence_ids_are_unique_and_stable(env):
    for i in range(3):
        put(env.write, doc(f"doc-{i}"))
    ids = [e["id"] for e in ground(env.read).json["evidence"]]
    assert len(ids) == len(set(ids)) == 3
    assert ids == [e["id"] for e in ground(env.read).json["evidence"]]


def test_unknown_fields_are_ignored_and_want_draft_is_known(env):
    put(env.write, doc())
    assert ground(env.read, surprise=1, want_draft=True).json["status"] == "found"


@pytest.mark.parametrize("field", ["as_of", "include_superseded", "tags"])
def test_narrowing_field_is_422_unsupported_field(env, field):
    extra: dict = {field: "2026-01-01" if field == "as_of" else True}
    r = ground(env.read, **extra)
    assert (r.status, r.json["error"], r.json["field"]) == (422, "unsupported_field", field)


def test_narrowing_field_is_accepted_when_supported(make_env):
    e = make_env(supports_overrides={"as_of": True, "tags": True})
    put(e.write, doc())
    assert ground(e.read, as_of="2026-01-01", tags=["x"]).status == 200
    assert ground(e.read, include_superseded=True).status == 422


@pytest.mark.parametrize(
    ("extra", "field"),
    [
        ({"query": ""}, "query"),
        ({"query": 7}, "query"),
        ({"labels": []}, "labels"),
        ({"labels": "public"}, "labels"),
        ({"labels": [1]}, "labels"),
        ({"deadline_ms": 0}, "deadline_ms"),
        ({"deadline_ms": "5"}, "deadline_ms"),
        ({"deadline_ms": True}, "deadline_ms"),
        ({"max_items": 0}, "max_items"),
        ({"max_items": 1.5}, "max_items"),
    ],
)
def test_invalid_fields_name_the_field(env, extra, field):
    body = {"query": QUERY, "labels": ["public"], "deadline_ms": 5000} | extra
    r = env.read.post("/v1/ground", body)
    assert (r.status, r.json["error"], r.json["field"]) == (422, "invalid", field)
    assert re.fullmatch(r"[0-9a-f]{16}", r.json["request_id"])


@pytest.mark.parametrize("missing", ["query", "labels", "deadline_ms"])
def test_missing_required_field_is_422(env, missing):
    body = {"query": QUERY, "labels": ["public"], "deadline_ms": 5000}
    del body[missing]
    assert env.read.post("/v1/ground", body).json["field"] == missing


def test_request_shape_errors(env):
    assert env.read.post("/v1/ground", ["x"]).status == 422
    r = env.read.post("/v1/ground", raw=b"{nope")
    assert (r.status, r.json["error"]) == (400, "invalid_json")
    assert env.read.post("/v1/ground", raw=b"[" * 100000).status == 413
    assert env.read.post("/v1/ground", raw=b"[" * 5000).status == 400
    assert env.read.post("/v1/ground", {"query": "x"}, ctype="text/plain").status == 415
    assert env.read.post("/v1/ground", {"query": "x"}, ctype=None).status == 415
    big = b'{"query": "' + b"a" * (64 * 1024) + b'"}'
    assert env.read.post("/v1/ground", raw=big).status == 413
    assert env.read.post("/v1/ground", raw=big[: 64 * 1024 - 1]).status == 400  # at the limit


def test_charset_in_content_type_is_fine(env):
    r = env.read.post(
        "/v1/ground",
        {"query": "x", "labels": ["a"], "deadline_ms": 5},
        ctype="application/json; charset=utf-8",
    )
    assert r.status == 200


def test_query_over_limit_is_none_input_too_long(make_env):
    q = "late payment fee credit cards"
    e = make_env(max_query_chars=len(q))
    put(e.write, doc())
    assert ground(e.read, q).json["status"] == "found"  # exactly at the limit
    over = ground(e.read, q + "s")
    assert over.json["reason"] == "input_too_long" and over.json["evidence"] == []


def test_deadline_is_clamped_not_rejected(make_env):
    e = make_env(max_deadline_ms=300, service_delay_s=0.0)
    put(e.write, doc())
    assert ground(e.read, deadline_ms=10**9).json["status"] == "found"


def test_service_delay_and_queue_time_against_the_deadline(make_env):
    e = make_env(service_delay_s=1.0)
    put(e.write, doc())
    t = time.monotonic()
    slow = ground(e.read, deadline_ms=5000)
    assert slow.json["status"] == "found" and time.monotonic() - t >= 1.0
    t = time.monotonic()
    late = ground(e.read, deadline_ms=100)
    took = time.monotonic() - t
    assert (late.status, late.json["status"], late.json["reason"]) == (200, "none", "deadline")
    assert took < 0.8  # answered at the deadline, not after the 1 s service time


def test_deadline_clamp_applies_to_the_wait(make_env):
    e = make_env(service_delay_s=0.4, max_deadline_ms=100)
    put(e.write, doc())
    assert ground(e.read, deadline_ms=60_000).json["reason"] == "deadline"


def test_concurrency_shed_is_429_with_retry_after(make_env):
    e = make_env(service_delay_s=0.5, max_concurrency=2)
    put(e.write, doc())
    out: list = []
    gate = threading.Barrier(5)

    def call():
        gate.wait()
        out.append(ground(e.read))

    threads = [threading.Thread(target=call) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    shed = [r for r in out if r.status == 429]
    assert len(out) == 5 and 1 <= len(shed) <= 3
    assert {r.status for r in out} <= {200, 429}
    assert all(r.headers["retry-after"] == "1" and r.json["error"] == "overloaded" for r in shed)
    assert ground(e.read).status == 200  # the slots are free again


def test_a_failed_request_gives_its_slot_back(make_env):
    e = make_env(max_concurrency=1)
    for _ in range(3):
        assert e.read.post("/v1/ground", {"query": ""}).status == 422
    assert ground(e.read).status == 200
