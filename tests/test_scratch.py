import json
import os

import pytest

from citelab.clients import Reply
from citelab.scratch import Journal, NotScratch, Scratch, ScratchError, doc_id, list_documents


class StubClient:
    """Plays back replies for a request and keeps what was asked."""

    def __init__(self, *replies: Reply):
        self.replies: list[Reply] = list(replies)
        self.calls: list[tuple[str, str]] = []

    def request(self, method, path, body=None, **_):
        self.calls.append((method, path))
        return self.replies.pop(0) if self.replies else Reply(200, b"{}")


def page(*records, next=None) -> Reply:
    return Reply(
        200, json.dumps({"documents": list(records), **({"next": next} if next else {})}).encode()
    )


def rec(ident, state="indexed") -> dict:
    return {"id": ident, "state": state}


def test_doc_id_follows_the_scheme_and_slugs_the_case_id():
    assert doc_id("a1b2c3", "I2.3") == "citelab-a1b2c3-i2-3"
    assert doc_id("a1b2c3", "I5.2.bom") == "citelab-a1b2c3-i5-2-bom"


def test_journal_is_written_and_synced_before_the_call_returns(tmp_path, monkeypatch):
    synced: list[int] = []
    monkeypatch.setattr(os, "fsync", synced.append)
    journal = Journal(tmp_path / "run" / "journal.jsonl")
    journal.append("put", "citelab-x-1")
    assert synced and json.loads(journal.path.read_text()) == {"op": "put", "id": "citelab-x-1"}


def test_pending_keeps_order_drops_repeats_and_withdrawn(tmp_path):
    journal = Journal(tmp_path / "j.jsonl")
    for op, ident in [("put", "b"), ("put", "a"), ("put", "b"), ("put", "w"), ("withdrawn", "w")]:
        journal.append(op, ident)
    assert journal.pending() == ["b", "a"]


def test_an_id_written_again_after_a_delete_is_pending_again(tmp_path):
    journal = Journal(tmp_path / "j.jsonl")
    for op in ("put", "deleted", "put"):
        journal.append(op, "a")
    journal.append("put", "b")
    journal.append("deleted", "b")
    assert journal.pending() == ["a"]


def test_pending_of_a_missing_journal_is_empty(tmp_path):
    assert Journal(tmp_path / "j.jsonl").pending() == []


def test_list_follows_the_cursor_and_encodes_it():
    client = StubClient(page(rec("a"), next="p&2=x"), page(rec("b")))
    assert [d["id"] for d in list_documents(client)] == ["a", "b"]
    assert client.calls[1] == ("GET", "/v1/documents?cursor=p%262%3Dx")


@pytest.mark.parametrize("reply", [Reply(503), Reply(0, failure="tls"), Reply(200, b"[]")])
def test_a_failed_listing_is_a_scratch_error_without_text(reply):
    with pytest.raises(ScratchError, match="cannot list documents"):
        list_documents(StubClient(reply))


def test_a_listing_that_never_ends_stops(monkeypatch):
    monkeypatch.setattr("citelab.scratch.MAX_PAGES", 3)
    client = StubClient(*[page(rec("a"), next=str(i)) for i in range(5)])
    with pytest.raises(ScratchError, match="does not end"):
        list_documents(client)
    assert len(client.calls) == 3


def scratch(tmp_path, *replies):
    client = StubClient(*replies)
    return Scratch(client, "r1", Journal(tmp_path / "j.jsonl")), client


def test_guard_accepts_an_empty_target_and_citelab_ids(tmp_path):
    s, _ = scratch(tmp_path, page(rec("citelab-old-1"), rec("citelab-old-2", "withdrawn")))
    assert len(s.guard()) == 2


def test_guard_refuses_any_document_that_is_not_citelabs(tmp_path):
    s, _ = scratch(tmp_path, page(rec("citelab-a"), rec("fees-cards")))
    with pytest.raises(NotScratch, match="not a scratch instance") as err:
        s.guard()
    assert "fees-cards" not in str(err.value)


def test_sweep_deletes_leftovers_as_unrouted_and_keeps_tombstones(tmp_path):
    s, client = scratch(tmp_path)
    swept = s.sweep([rec("citelab-a"), rec("citelab-t", "withdrawn")])
    assert swept == (1, []) and client.calls == [
        ("DELETE", "/v1/documents/citelab-a?reason=unrouted")
    ]
    assert s.tombstones([rec("citelab-t", "withdrawn"), rec("citelab-a")]) == 1


def test_cleanup_deletes_every_journalled_id_but_not_withdrawn_ones(tmp_path):
    s, client = scratch(tmp_path)
    for ident in ("citelab-a", "citelab-b", "citelab-w"):
        s.before_put(ident)
    s.withdrawn("citelab-w")
    assert s.cleanup() == []
    assert [c[1] for c in client.calls] == [
        "/v1/documents/citelab-a?reason=unrouted",
        "/v1/documents/citelab-b?reason=unrouted",
    ]


def test_a_held_id_survives_case_cleanups_and_goes_in_the_final_one(tmp_path):
    s, client = scratch(tmp_path)
    s.before_put("citelab-seed")
    s.hold("citelab-seed")
    s.before_put("citelab-a")
    assert s.cleanup() == [] and [c[1] for c in client.calls] == [
        "/v1/documents/citelab-a?reason=unrouted"
    ]
    assert s.cleanup() == [] and len(client.calls) == 1  # already deleted: not asked again
    assert s.cleanup(final=True) == [] and len(client.calls) == 2
    assert s.journal.pending() == []


def test_cleanup_retries_a_transient_failure_then_reports_leftovers(tmp_path, monkeypatch):
    monkeypatch.setattr("citelab.scratch.time.sleep", lambda _: None)
    s, client = scratch(tmp_path, Reply(503), Reply(0, failure="timeout"), Reply(200, b"{}"))
    s.before_put("citelab-a")
    assert s.cleanup() == []
    assert len(client.calls) == 3
    s2, client2 = scratch(tmp_path / "x", *[Reply(503)] * 3)
    s2.before_put("citelab-b")
    assert s2.cleanup() == ["citelab-b"] and len(client2.calls) == 3


def test_sweep_reports_the_ids_it_could_not_delete(tmp_path):
    s, _ = scratch(tmp_path, Reply(403), Reply(200))
    assert s.sweep([rec("citelab-a"), rec("citelab-b")]) == (1, ["citelab-a"])


@pytest.mark.parametrize(
    "ident",
    [
        "citelab-x?reason=withdrawn&",
        "citelab-a/../b",
        "citelab-",
        "citelab-A",
        "citelab-a b",
        7,
        None,
    ],
)
def test_a_provider_id_that_is_not_a_plain_citelab_id_is_never_used_in_a_path(tmp_path, ident):
    s, client = scratch(tmp_path, page({"id": ident, "state": "indexed"}))
    with pytest.raises(NotScratch):
        s.guard()
    assert client.calls == [("GET", "/v1/documents")]


@pytest.mark.parametrize("cursor", [7, ["x"], True])
def test_a_cursor_that_is_not_a_string_ends_the_listing_with_an_error(cursor):
    client = StubClient(Reply(200, json.dumps({"documents": [], "next": cursor}).encode()))
    with pytest.raises(ScratchError, match="does not end"):
        list_documents(client)


def test_a_cursor_that_repeats_stops_after_one_extra_page():
    client = StubClient(*[page(rec("a"), next="same")] * 50)
    with pytest.raises(ScratchError, match="does not end"):
        list_documents(client)
    assert len(client.calls) == 2


def test_a_listing_with_too_many_records_stops(monkeypatch):
    monkeypatch.setattr("citelab.scratch.MAX_RECORDS", 3)
    client = StubClient(*[page(rec("a"), rec("b"), next=str(i)) for i in range(50)])
    with pytest.raises(ScratchError, match="does not end"):
        list_documents(client)
    assert len(client.calls) == 2


def test_a_404_on_an_unrouted_delete_means_gone(tmp_path):
    s, client = scratch(tmp_path, Reply(404))
    s.before_put("citelab-a")
    assert s.cleanup(final=True) == [] and s.journal.pending() == []


def test_a_tls_failure_is_not_retried_but_a_timeout_and_retry_after_are(tmp_path, monkeypatch):
    waits: list[float] = []
    monkeypatch.setattr("citelab.scratch.time.sleep", waits.append)
    s, client = scratch(tmp_path, Reply(0, failure="tls"))
    s.before_put("citelab-a")
    assert s.cleanup() == ["citelab-a"] and len(client.calls) == 1 and waits == []
    s2, client2 = scratch(tmp_path / "y", Reply(429, retry_after=3.0), Reply(200))
    s2.before_put("citelab-b")
    assert s2.cleanup() == [] and waits == [3.0]


def test_cleanup_does_not_retry_a_definite_refusal(tmp_path):
    s, client = scratch(tmp_path, Reply(403))
    s.before_put("citelab-a")
    assert s.cleanup() == ["citelab-a"] and len(client.calls) == 1
