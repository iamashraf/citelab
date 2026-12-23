import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from citelab.documents import DocSpec, content_sha256
from fake.fake_docs import BAD_TEXT, doc, put

GOOD_TEXT = [
    "# Title\n\nOne paragraph",
    "# T\n\nPara one.\n\nPara two.\n\n## Sub\n\nmore\n",
    "# £ fees\n\n£12\n",
]


@pytest.mark.parametrize("text", BAD_TEXT.values(), ids=BAD_TEXT.keys())
def test_bad_text_is_422_field_text(env, text):
    r = put(env.write, doc().with_(text=text))
    assert (r.status, r.json["error"], r.json["field"]) == (422, "invalid", "text")
    assert env.p.documents == {}


@pytest.mark.parametrize("text", GOOD_TEXT)
def test_good_text_shapes(env, text):
    assert put(env.write, doc().with_(text=text)).status == 200


def test_put_creates_and_replies_with_state_never_text(env):
    spec = doc(tags=("fees",), supersedes=("old-fees",))
    r = put(env.write, spec)
    j = r.json
    assert r.status == 200 and j["state"] == "indexed" and j["revision"] == 1
    assert j["id"] == "fees-cards" and "text" not in j
    assert j["labels"] == ["public", "verified"] and j["tags"] == ["fees"]
    assert j["supersedes"] == ["old-fees"] and j["effective_date"] == "2026-01-01"
    assert j["content_sha256"] == content_sha256(spec.text)
    assert j["record_sha256"] == spec.record_sha256()
    assert j["applied_index_version"] == j["index_version"] == env.p.index_version
    assert j["updated_at"].endswith("Z")


def test_record_sha256_test_vector_from_cases_md(env):
    spec = DocSpec(
        "fees-cards-2026",
        "# Card fees\n\nThe late payment fee is £12.\n",
        ("verified", "public"),
        "2026-01-01",
    )
    want = "2e758a3ab774073243b06a686ee5c2896fb6abfb15634525bbf5a906e7aac1cb"
    assert put(env.write, spec).json["record_sha256"] == want


def test_unknown_and_optional_fields_are_ignored(env):
    r = put(env.write, doc(), approved_by="someone", source="urn:x", extra={"a": 1})
    assert r.status == 200


def test_revision_defaults_to_one_and_rules_i2(env):
    spec = doc()
    first = put(env.write, spec)
    assert first.json["revision"] == 1
    v1 = env.p.index_version
    again = put(env.write, spec)
    assert again.status == 200 and again.json == first.json
    assert env.p.index_version == v1  # a no-op never moves it
    assert put(env.write, spec.with_(revision=1)).status == 200  # explicit 1 is the same record
    changed = spec.with_(text="# Card fees\n\nA different late payment fee paragraph.\n")
    r = put(env.write, changed)
    assert (r.status, r.json["error"]) == (409, "revision_conflict")
    r = put(env.write, spec.with_(labels=("public",)))  # a label change alone is a conflict
    assert (r.status, r.json["error"]) == (409, "revision_conflict")
    assert env.p.index_version == v1
    up = put(env.write, changed.with_(revision=3))
    assert up.status == 200 and up.json["revision"] == 3 and env.p.index_version != v1
    stale = put(env.write, spec.with_(revision=2))
    assert (stale.status, stale.json["error"]) == (409, "stale_revision")
    assert env.p.documents["fees-cards"].text == changed.text


@pytest.mark.parametrize("rev", [0, -1, "1", 1.5, True])
def test_bad_revision_is_422(env, rev):
    r = put(env.write, doc(), revision=rev)
    assert (r.status, r.json["field"]) == (422, "revision")


@pytest.mark.parametrize(
    "doc_id",
    ["Bad", "under_score", "-lead", "admin", "index", "a" * 101, "ok%0A", "sp%20ace", "dot.dot"],
)
def test_bad_id_is_422_field_id(env, doc_id):
    r = env.write.put(f"/v1/documents/{doc_id}", doc().body())
    assert (r.status, r.json["field"]) == (422, "id")


def test_id_length_boundary_and_nested_path(env):
    assert put(env.write, doc("a" * 100)).status == 200
    assert env.write.put("/v1/documents/a/b", doc().body()).status == 404
    assert env.write.put("/v1/documents/", doc().body()).status == 404


@pytest.mark.parametrize(
    "labels", [[], ["bad label"], ["-x"], ["a" * 65], [1], "public", ["public"] * 33]
)
def test_bad_labels_are_422(env, labels):
    r = put(env.write, doc(), labels=labels)
    assert (r.status, r.json["field"]) == (422, "labels")


def test_missing_labels_is_422(env):
    body = doc().body()
    del body["labels"]
    assert env.write.put("/v1/documents/fees-cards", body).json["field"] == "labels"


def test_label_outside_ingest_labels_is_403(make_env):
    e = make_env()
    r = put(e.write, doc(), labels=["public", "secret"])
    assert (r.status, r.json["error"], r.json["field"]) == (403, "label_not_allowed", "labels")
    open_ = make_env(ingest_labels=None)
    assert put(open_.write, doc(), labels=["public", "secret"]).status == 200


def test_label_boundaries_are_accepted(make_env):
    e = make_env(ingest_labels=None)
    many = [f"l{i}" for i in range(32)]
    assert put(e.write, doc(), labels=many).status == 200
    assert put(e.write, doc("two"), labels=["A" + "b" * 63, "a.b:c_d-e"]).status == 200


def _day(n: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=n)).isoformat()


@pytest.mark.parametrize("date", ["2026-W01", "20260101", "2026-1-1", "2026-02-30", "", 5, "x"])
def test_bad_dates_are_422(env, date):
    r = put(env.write, doc(), effective_date=date)
    assert (r.status, r.json["field"]) == (422, "effective_date")


def test_date_window_is_one_day_ahead(env):
    assert put(env.write, doc("today"), effective_date=_day(0)).status == 200
    assert put(env.write, doc("tomorrow"), effective_date=_day(1)).status == 200
    r = put(env.write, doc("later"), effective_date=_day(2))
    assert (r.status, r.json["field"]) == (422, "effective_date")
    assert put(env.write, doc("past"), effective_date="1999-12-31").status == 200


def test_sha_mismatch_and_missing(env):
    wrong = hashlib.sha256(b"x").hexdigest()
    r = put(env.write, doc(), content_sha256=wrong)
    assert (r.status, r.json["error"], r.json["field"]) == (422, "sha_mismatch", "content_sha256")
    upper = content_sha256(doc().text).upper()
    assert put(env.write, doc(), content_sha256=upper).json["error"] == "sha_mismatch"
    body = doc().body()
    del body["content_sha256"]
    r = env.write.put("/v1/documents/fees-cards", body)
    assert (r.status, r.json["error"], r.json["field"]) == (422, "invalid", "content_sha256")


@pytest.mark.parametrize("tags", [["a b"], ["a,b"], [""], "x", [1]])
def test_bad_tags_are_422(env, tags):
    assert put(env.write, doc(), tags=tags).json["field"] == "tags"


def test_text_size_limit_is_in_bytes(make_env):
    e = make_env(max_document_bytes=200)
    head = "# T\n\n"
    exact = head + "a" * (200 - len(head))
    assert put(e.write, doc().with_(text=exact)).status == 200
    r = put(e.write, doc().with_(text=exact + "a"))
    assert (r.status, r.json["error"], r.json["field"]) == (413, "too_large", "text")
    multi = head + "£" * ((200 - len(head)) // 2 + 1)  # fewer characters, more bytes
    assert put(e.write, doc("m").with_(text=multi)).status == 413


def test_document_cap_counts_live_documents_only(make_env):
    e = make_env(max_documents=2)
    assert put(e.write, doc("one")).status == 200
    assert put(e.write, doc("two")).status == 200
    r = put(e.write, doc("three"))
    assert (r.status, r.json["error"], r.json["field"]) == (413, "too_large", "documents")
    assert put(e.write, doc("two").with_(revision=2)).status == 200  # a replace is not new
    assert e.write.delete("/v1/documents/one").status == 200  # a tombstone frees its place
    assert put(e.write, doc("three")).status == 200
    assert put(e.write, doc("four")).status == 413


def test_body_limit_is_413_before_reading(make_env):
    e = make_env(max_document_bytes=100)
    limit = 6 * 100 + 16384
    pad = limit - len(json.dumps(doc().body(junk=""))) - 0
    assert put(e.write, doc(), junk="x" * pad).status == 200  # exactly at the limit
    r = put(e.write, doc(), junk="x" * (pad + 1))
    assert (r.status, r.json["error"]) == (413, "too_large")
    assert put(e.write, doc(), junk="x" * 500_000).status == 413  # the reply survives a big body


def test_content_type_and_json_errors(env):
    path = "/v1/documents/fees-cards"
    assert env.write.put(path, doc().body(), ctype="text/plain").status == 415
    assert env.write.put(path, doc().body(), ctype=None).status == 415
    assert env.write.put(path, raw=b"{bad").status == 400
    assert env.write.put(path, raw=b"").status == 400
    assert env.write.put(path, ["a"]).status == 422
    assert env.write.put(path, 3).status == 422


def test_dry_run_checks_everything_and_stores_nothing(env):
    spec = doc()
    before = env.p.index_version
    r = put(env.write, spec, "?dry_run=true")
    assert r.status == 200 and r.json == {
        "valid": True,
        "id": "fees-cards",
        "revision": 1,
        "record_sha256": spec.record_sha256(),
        "content_sha256": content_sha256(spec.text),
        "index_version": before,
    }
    assert env.p.documents == {} and env.write.get("/v1/documents/fees-cards").status == 404
    bad = put(env.write, spec.with_(text="nope"), "?dry_run=true")
    assert (bad.status, bad.json["field"]) == (422, "text")
    put(env.write, spec)
    assert put(env.write, spec.with_(labels=("public",)), "?dry_run=true").status == 409
    assert put(env.write, spec.with_(revision=2), "?dry_run=true").status == 200
    assert env.p.documents["fees-cards"].revision == 1


def test_dry_run_sees_the_document_cap_and_tombstones(make_env):
    e = make_env(max_documents=1)
    put(e.write, doc("one"))
    assert put(e.write, doc("two"), "?dry_run=true").status == 413
    e.write.delete("/v1/documents/one")
    assert put(e.write, doc("one"), "?dry_run=true").status == 409
