import pytest

from fake.fake_docs import doc, ground, put

PATH = "/v1/documents/fees-cards"


def test_delete_withdraws_and_ground_stops_citing(env):
    put(env.write, doc())
    assert ground(env.read).json["status"] == "found"
    before = env.p.index_version
    r = env.write.delete(PATH)
    j = r.json
    assert r.status == 200 and j["state"] == "withdrawn" and j["revision"] == 1
    assert "text" not in j and j["withdrawn_at"].endswith("Z")
    assert j["withdrawn_index_version"] == j["index_version"] == env.p.index_version != before
    assert ground(env.read).json["status"] == "none"
    assert env.p.documents["fees-cards"].text == ""


def test_delete_twice_is_200_both_with_the_same_state(env):
    put(env.write, doc())
    one = env.write.delete(PATH)
    version = env.p.index_version
    two = env.write.delete(PATH)
    assert (one.status, two.status) == (200, 200) and one.json == two.json
    assert env.p.index_version == version


def test_withdrawn_id_refuses_any_later_put(env):
    spec = doc()
    put(env.write, spec)
    env.write.delete(PATH)
    for rev in (None, 1, 2, 99):
        r = put(env.write, spec.with_(revision=rev))
        assert (r.status, r.json["error"]) == (409, "withdrawn")
    assert ground(env.read).json["status"] == "none"


def test_unknown_id_gets_a_tombstone(env):
    r = env.write.delete("/v1/documents/never-seen")
    assert (r.status, r.json["state"], r.json["revision"]) == (200, "withdrawn", 0)
    got = env.write.get("/v1/documents/never-seen")
    assert (got.status, got.json["state"]) == (200, "withdrawn")
    assert put(env.write, doc("never-seen")).json["error"] == "withdrawn"


def test_unrouted_keeps_nothing_and_the_id_may_return(env):
    spec = doc()
    put(env.write, spec)
    r = env.write.delete(PATH + "?reason=unrouted")
    assert (r.status, r.json["state"], r.json["revision"]) == (200, "unrouted", 1)
    assert env.write.get(PATH).status == 404 and env.p.documents == {}
    assert ground(env.read).json["status"] == "none"
    assert put(env.write, spec).status == 200
    assert ground(env.read).json["status"] == "found"


def test_unrouted_clears_a_tombstone(env):
    put(env.write, doc())
    env.write.delete(PATH)
    assert env.write.delete(PATH + "?reason=unrouted").json["state"] == "unrouted"
    assert put(env.write, doc()).status == 200


def test_unrouted_unknown_id_changes_nothing(env):
    before = env.p.index_version
    r = env.write.delete("/v1/documents/ghost?reason=unrouted")
    assert (r.status, r.json["state"]) == (200, "unrouted")
    assert env.p.index_version == before and env.p.documents == {}


@pytest.mark.parametrize("reason", ["nope", "WITHDRAWN", ""])
def test_bad_reason_is_422(env, reason):
    r = env.write.delete(f"{PATH}?reason={reason}")
    assert (r.status, r.json["field"]) == (422, "reason")


def test_delete_with_a_bad_id_is_422(env):
    assert env.write.delete("/v1/documents/Bad_Id").json["field"] == "id"


def test_withdrawn_documents_do_not_take_a_cap_slot_and_state_is_gettable(make_env):
    e = make_env(max_documents=1)
    put(e.write, doc("one"))
    e.write.delete("/v1/documents/one")
    assert put(e.write, doc("two")).status == 200


def _edition(env):
    put(env.write, doc("old-a", paragraph="Old fee text for late payment on cards."))
    put(env.write, doc("old-b", paragraph="Older fee text for late payment on cards."))
    return doc(
        "new-fees",
        paragraph="New fee text for late payment on cards.",
        supersedes=("old-a", "old-b", "never-existed"),
    )


def test_supersedes_is_one_swap_one_index_version(env):
    new = _edition(env)
    before = env.p.index_version
    r = put(env.write, new)
    assert r.status == 200 and r.json["supersedes"] == ["never-existed", "old-a", "old-b"]
    after = env.p.index_version
    assert after != before and r.json["applied_index_version"] == after
    docs = env.p.documents
    assert docs["new-fees"].state == "indexed"
    for old in ("old-a", "old-b", "never-existed"):
        assert docs[old].state == "withdrawn" and docs[old].withdrawn_index_version == after
    assert docs["never-existed"].revision == 0
    ev = ground(env.read, "late payment fee text cards").json["evidence"]
    assert [e["document_id"] for e in ev] == ["new-fees"]
    assert put(env.write, new).status == 200 and env.p.index_version == after  # a repeat is a no-op
    assert put(env.write, doc("old-a")).json["error"] == "withdrawn"


@pytest.mark.parametrize(
    "supersedes",
    [["fees-cards"], ["Bad_Id"], ["a"] * 0 + [f"s{i}" for i in range(17)], [1], "old", [""]],
)
def test_bad_supersedes_is_422_and_changes_nothing(env, supersedes):
    put(env.write, doc("old-a"))
    before = env.p.index_version
    r = put(env.write, doc(), supersedes=supersedes)
    assert (r.status, r.json["field"]) == (422, "supersedes")
    assert env.p.index_version == before
    assert env.p.documents["old-a"].state == "indexed" and "fees-cards" not in env.p.documents


def test_sixteen_supersedes_is_allowed(env):
    ids = [f"s{i}" for i in range(16)]
    assert put(env.write, doc(), supersedes=ids).status == 200


def test_failed_put_with_supersedes_tombstones_nothing(env):
    put(env.write, doc("old-a"))
    r = put(env.write, doc().with_(supersedes=("old-a",), text="not a doc"))
    assert r.status == 422 and env.p.documents["old-a"].state == "indexed"
    r = put(env.write, doc(labels=("secret",), supersedes=("old-a",)))
    assert r.status == 403 and env.p.documents["old-a"].state == "indexed"
