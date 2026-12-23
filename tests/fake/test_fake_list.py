import time
from urllib.parse import quote

import pytest

from fake.fake_docs import doc, ground, put

PATH = "/v1/documents/fees-cards"


def test_get_one_state_never_text(env):
    put(env.write, doc())
    r = env.write.get(PATH)
    assert r.status == 200 and "text" not in r.json
    assert {
        "id",
        "revision",
        "state",
        "content_sha256",
        "record_sha256",
        "labels",
        "supersedes",
        "tags",
        "effective_date",
        "updated_at",
        "applied_index_version",
        "index_version",
    } <= set(r.json)
    assert env.write.get("/v1/documents/nope").json == {"error": "not_found"}
    assert env.write.get("/v1/documents/nope").status == 404


def _fill(env, n):
    for i in range(n):
        put(env.write, doc(f"doc-{i:02d}"))


def test_list_is_sorted_paged_and_never_has_text(env):
    _fill(env, 12)
    seen, cursor, pages = [], None, 0
    while True:
        r = env.write.get("/v1/documents" + (f"?cursor={cursor}" if cursor else ""))
        assert r.status == 200
        page = r.json["documents"]
        assert len(page) <= 5 and all("text" not in d for d in page)
        seen += [d["id"] for d in page]
        pages += 1
        cursor = r.json.get("next")
        if cursor is None:
            break
    assert pages == 3 and seen == sorted(seen) == [f"doc-{i:02d}" for i in range(12)]


def test_exactly_one_page_has_no_next(env):
    _fill(env, 5)
    r = env.write.get("/v1/documents")
    assert len(r.json["documents"]) == 5 and "next" not in r.json
    assert env.write.get("/v1/documents").json != {}


def test_empty_list(env):
    assert env.write.get("/v1/documents").json == {"documents": []}


def test_ordering_is_by_code_point(env):
    for i in ("b", "a-1", "a", "0z", "a0"):
        put(env.write, doc(i))
    ids = [d["id"] for d in env.write.get("/v1/documents").json["documents"]]
    assert ids == sorted(ids) == ["0z", "a", "a-1", "a0", "b"]


def test_cursor_is_urlsafe_and_bad_cursor_is_422(env):
    _fill(env, 6)
    cursor = env.write.get("/v1/documents").json["next"]
    assert cursor == quote(cursor, safe="")
    assert env.write.get("/v1/documents?cursor=!!!").json["field"] == "cursor"
    assert env.write.get("/v1/documents?cursor=%FF%FE").status == 422


def test_state_filter_and_tombstones_in_the_list(env):
    put(env.write, doc("live"))
    put(env.write, doc("gone"))
    env.write.delete("/v1/documents/gone")
    env.write.delete("/v1/documents/unknown-id")
    states = {d["id"]: d["state"] for d in env.write.get("/v1/documents").json["documents"]}
    assert states == {"gone": "withdrawn", "live": "indexed", "unknown-id": "withdrawn"}
    only = env.write.get("/v1/documents?state=withdrawn").json["documents"]
    assert [d["id"] for d in only] == ["gone", "unknown-id"]
    assert [d["id"] for d in env.write.get("/v1/documents?state=indexed").json["documents"]] == [
        "live"
    ]
    assert env.write.get("/v1/documents?state=failed").json == {"documents": []}
    r = env.write.get("/v1/documents?state=bogus")
    assert (r.status, r.json["field"]) == (422, "state")


def test_updated_since(env):
    put(env.write, doc("early"))
    time.sleep(0.05)
    stamp = env.write.get("/v1/documents").json["documents"][0]["updated_at"]
    time.sleep(0.05)
    put(env.write, doc("late"))

    def ids(value):
        r = env.write.get("/v1/documents?updated_since=" + quote(value, safe=""))
        assert r.status == 200, r.raw
        return [d["id"] for d in r.json["documents"]]

    assert ids("2000-01-01T00:00:00Z") == ["early", "late"]
    assert ids("2999-01-01T00:00:00+00:00") == []
    assert ids("2000-01-01T05:00:00+05:00") == ["early", "late"]
    assert ids(stamp) == ["early", "late"]  # at or after
    assert ids("2999-01-01T00:00:00-05:00") == []


@pytest.mark.parametrize("value", ["2026-01-01T00:00:00", "2026-01-01", "yesterday", ""])
def test_updated_since_without_a_zone_or_garbage_is_422(env, value):
    r = env.write.get("/v1/documents?updated_since=" + quote(value, safe=""))
    assert (r.status, r.json["error"], r.json["field"]) == (422, "invalid", "updated_since")


def test_unescaped_plus_in_updated_since_still_parses(env):
    assert env.write.get("/v1/documents?updated_since=2000-01-01T00:00:00+00:00").status == 200


def test_async_put_is_202_pending_then_indexed(make_env):
    e = make_env(ingest_async=True)
    spec = doc()
    r = put(e.write, spec)
    assert r.status == 202 and r.headers["retry-after"] == "1"
    assert r.json["state"] == "pending" and r.json["poll_after_ms"] > 0
    pending = e.write.get(PATH)
    assert (pending.status, pending.json["state"]) == (200, "pending")  # only the PUT is 202
    assert ground(e.read).json["status"] == "none"  # not visible while pending
    version = e.p.index_version
    for _ in range(100):
        got = e.write.get(PATH)
        if got.json["state"] == "indexed":
            break
        time.sleep(0.02)
    assert got.status == 200 and got.json["applied_index_version"] == e.p.index_version != version
    assert got.json["record_sha256"] == spec.record_sha256() and "poll_after_ms" not in got.json
    assert ground(e.read).json["status"] == "found"


def test_async_supersede_swaps_when_indexed(make_env):
    e = make_env(ingest_async=True)
    put(e.write, doc("old-a"))
    time.sleep(0.4)
    put(e.write, doc("new-a", supersedes=("old-a",)))
    assert e.p.documents["old-a"].state == "indexed"  # still the live edition while pending
    time.sleep(0.4)
    assert e.p.documents["old-a"].state == "withdrawn" and e.p.documents["new-a"].state == "indexed"


def test_async_delete_while_pending_wins(make_env):
    e = make_env(ingest_async=True)
    put(e.write, doc())
    e.write.delete(PATH)
    time.sleep(0.4)
    assert e.write.get(PATH).json["state"] == "withdrawn"
    assert ground(e.read).json["status"] == "none"


def test_repeat_put_while_pending_is_not_a_new_job(make_env):
    e = make_env(ingest_async=True)
    spec = doc()
    assert put(e.write, spec).status == 202
    again = put(e.write, spec)
    assert again.status == 202 and again.json["revision"] == 1
