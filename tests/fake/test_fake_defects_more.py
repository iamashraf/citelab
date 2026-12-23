"""One case per label, async, listing and log defect (I6 to I8)."""

from datetime import datetime, timedelta

import pytest

from fake.fake_cases import Case, check, seed
from fake.fake_docs import FEE, doc, ground, put
from waiting import settle_async

NEW_FEE = "# Card fees\n\nThe late payment fee is now fifteen pounds for credit cards.\n"


def _list(e, query=""):
    return e.write.get("/v1/documents" + query)


def _async_state(e):
    put(e.write, doc())
    settle_async(e.p)
    return e.write.get("/v1/documents/fees-cards").json["state"]


def _two_revisions(e):
    put(e.write, doc())
    put(e.write, doc(revision=2).with_(text=NEW_FEE))
    return len(ground(e.read).json["evidence"])


def _state_filter(e):
    seed(e, 2)
    e.write.delete("/v1/documents/doc-0")
    return len(_list(e, "?state=withdrawn").json["documents"])


def _since_ignored(e):
    seed(e)
    return len(_list(e, "?updated_since=2999-01-01T00:00:00Z").json["documents"])


def _written_at(e):
    """The id and updated_at of a written record, whose time has a fraction."""
    for n in range(3):
        put(e.write, doc(f"doc-{n}"))
        at = e.write.get(f"/v1/documents/doc-{n}").json["updated_at"]
        if not at.endswith(".000Z"):
            break
    return f"doc-{n}", at


def _since_at_write(e):
    ident, at = _written_at(e)
    if at.endswith(".000Z"):  # whole seconds: a conformant filter half a second later floors back
        at = (datetime.fromisoformat(at) + timedelta(seconds=0.5)).isoformat()
    listed = _list(e, "?updated_since=" + at.replace("+00:00", "Z")).json["documents"]
    return ident in [d["id"] for d in listed]


def _second_stamp_not_before_first(e):
    put(e.write, doc("doc-0"))
    put(e.write, doc("doc-1"))
    stamps = [e.write.get(f"/v1/documents/doc-{n}").json["updated_at"] for n in (0, 1)]
    return stamps[1] >= stamps[0]


def _since_after_gap(e):
    # a record 1.2 s older than the filter must not be listed: a floor is at most 1 s
    ident, at = _written_at(e)
    since = datetime.fromisoformat(at) + timedelta(seconds=1.2)
    listed = _list(e, "?updated_since=" + since.isoformat().replace("+00:00", "Z"))
    return ident in [d["id"] for d in listed.json["documents"]]


def _lists_equal(e):
    seed(e, 2)
    return _list(e).json == _list(e).json


def _sorted(e):
    for name in ("b", "c", "a"):
        put(e.write, doc(name))
    ids = [d["id"] for d in _list(e).json["documents"]]
    return ids == sorted(ids)


def _page_two_repeats(e):
    seed(e, 7)
    one = _list(e).json
    two = _list(e, "?cursor=" + one["next"]).json["documents"]
    return two[0]["id"] == one["documents"][-1]["id"]


def _log_has_title(e):
    put(e.write, doc(title="Secret Title"))
    return "Secret Title" in e.log_path.read_text()


def _list_has_text(e):
    seed(e)
    return "text" in _list(e).json["documents"][0]


CASES = {
    "empty_labels_ok": Case(lambda e: put(e.write, doc(), labels=[]).status, 422, 200),
    "ingest_labels_ignored": Case(
        lambda e: put(e.write, doc(), labels=["secret"]).status, 403, 200
    ),
    "labels_any": Case(
        lambda e: (put(e.write, doc()), ground(e.read, labels=["public"]).json["status"])[1],
        "none",
        "found",
    ),
    "async_never_indexed": Case(_async_state, "indexed", "pending", {"ingest_async": True}),
    "two_revisions_visible": Case(_two_revisions, 1, 2),
    "list_has_text": Case(_list_has_text, False, True),
    "state_filter_ignored": Case(_state_filter, 1, 2),
    "naive_updated_since_ok": Case(
        lambda e: _list(e, "?updated_since=2000-01-01T00:00:00").status, 422, 200
    ),
    "updated_since_ignored": Case(_since_ignored, 0, 1),
    "updated_since_stamp_floored": Case(_since_at_write, True, False),
    "updated_since_compare_floored": Case(_since_at_write, True, False),
    "updated_at_backwards": Case(_second_stamp_not_before_first, True, False),
    "updated_since_rounded_up": Case(_since_at_write, True, False),
    "updated_since_floor_3s": Case(_since_after_gap, False, True),
    "updated_since_floor_1500ms": Case(_since_after_gap, False, True),
    "list_unstable": Case(_lists_equal, True, False),
    "list_unsorted": Case(_sorted, True, False),
    "cursor_repeats": Case(_page_two_repeats, False, True),
    "log_leaks_text": Case(_log_has_title, False, True),
}


@pytest.mark.parametrize("name", CASES)
def test_defect(make_env, tmp_path, name):
    check(make_env, tmp_path, name, CASES[name])


def test_ground_still_finds_the_new_revision_only(make_env):
    e = make_env()
    put(e.write, doc())
    put(e.write, doc(revision=2).with_(text=NEW_FEE))
    (ev,) = ground(e.read).json["evidence"]
    assert "fifteen" in ev["text"] and FEE not in ev["text"]
