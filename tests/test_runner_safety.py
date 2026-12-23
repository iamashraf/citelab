"""Hostile or odd provider answers must stop or skip a run, never write to a non-scratch target."""

import json
from types import SimpleNamespace

import pytest

from citelab.clients import Reply
from citelab.config import load_target
from citelab.documents import DocSpec, body_text
from citelab.fake import FakeProvider
from citelab.record import sanitize_reason
from citelab.runner import RunError, RunOptions, _check_id_rules, run_suite
from citelab.scratch import Journal, Scratch
from citelab.suites.base import Case
from citelab.suites.catalog import load_suite
from citelab.suites.context import Ctx
from fake.fake_client import server_tls
from support import write_target

ID_PATTERN = "^[a-z0-9][a-z0-9-]{0,99}$"


class Stub:
    def __init__(self, *replies: Reply):
        self.replies: list[Reply] = list(replies)
        self.calls: list[tuple[str, str]] = []

    def request(self, method, path, body=None, **_):
        self.calls.append((method, path))
        return self.replies.pop(0)


def ctx_with(stub: Stub, tmp_path, scratch: bool = True) -> Ctx:
    s = Scratch(stub, "r1", Journal(tmp_path / "j.jsonl")) if scratch else None
    return Ctx(SimpleNamespace(ingest=stub), {}, s, "r1")  # type: ignore[arg-type]


def test_a_write_without_a_scratch_namespace_is_a_bug_not_a_request(tmp_path):
    stub = Stub()
    ctx = ctx_with(stub, tmp_path, scratch=False)
    spec = DocSpec("citelab-r1-x", body_text("T", "P."), ("citelab",), "2026-01-01")
    with pytest.raises(RuntimeError, match="scratch"):
        ctx.put(spec)
    with pytest.raises(RuntimeError, match="scratch"):
        ctx.delete(spec.id, "withdrawn")
    assert stub.calls == []


def test_a_dry_run_may_go_without_a_scratch_namespace(tmp_path):
    stub = Stub(Reply(404))
    spec = DocSpec("citelab-r1-x", body_text("T", "P."), ("citelab",), "2026-01-01")
    assert ctx_with(stub, tmp_path, scratch=False).put(spec, dry_run=True).status == 404
    assert stub.calls == [("PUT", "/v1/documents/citelab-r1-x?dry_run=true")]


def test_a_withdraw_that_failed_is_still_cleaned_up_like_any_document(tmp_path):
    stub = Stub(Reply(500), Reply(200, b'{"state": "withdrawn"}'))
    ctx = ctx_with(stub, tmp_path)
    ctx.scratch.before_put("citelab-r1-a")  # type: ignore[union-attr]
    ctx.delete("citelab-r1-a", "withdrawn")  # the provider answered 500: no tombstone is known
    assert ctx.scratch.journal.pending() == ["citelab-r1-a"]  # type: ignore[union-attr]
    ctx.delete("citelab-r1-a", "withdrawn")  # now it is a tombstone, left on purpose
    assert ctx.scratch.journal.pending() == []  # type: ignore[union-attr]


def test_an_unrouted_delete_that_worked_is_not_asked_again(tmp_path):
    ctx = ctx_with(Stub(Reply(200, b'{"state": "unrouted"}')), tmp_path)
    ctx.scratch.before_put("citelab-r1-a")  # type: ignore[union-attr]
    ctx.delete("citelab-r1-a", "unrouted")
    assert ctx.scratch.journal.pending() == []  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("limits", "message"),
    [
        ({"document_id_pattern": 5}, "differs from the contract"),
        ({"document_id_pattern": "(a|a)*" * 20 + "b"}, "differs from the contract"),
        ({"document_id_pattern": ID_PATTERN, "reserved_ids": 5}, "reserved_ids"),
        ({"document_id_pattern": ID_PATTERN, "reserved_ids": [1]}, "reserved_ids"),
    ],
)
def test_odd_id_rules_from_the_provider_stop_the_run_without_running_them(limits, message):
    case = Case("B1.1", "B1", "t", lambda ctx: None, frozenset())
    with pytest.raises(RunError, match=message):
        _check_id_rules(limits, "abc123", [case])


def test_a_reserved_citelab_id_stops_the_run():
    case = Case("B1.1", "B1", "t", lambda ctx: None, frozenset())
    with pytest.raises(RunError, match="do not fit"):
        _check_id_rules({"reserved_ids": ["citelab-abc123-b1-1-xx"]}, "abc123", [case])


@pytest.fixture
def start(tmp_path, pki, ids):
    started = []

    def make(scratch: bool = True, **kw):
        fake = FakeProvider(server_tls(pki), **kw)
        started.append(fake)
        path = write_target(tmp_path / "t", pki, ids, fake.url, scratch=scratch)
        return fake, load_target(path)

    yield make
    for fake in started:
        fake.stop()


def test_ingest_off_on_a_target_not_marked_scratch_probes_nothing(start, tmp_path):
    fake, target = start(scratch=False, ingest=False)
    record, _ = run_suite(target, RunOptions(tmp_path / "runs", only=frozenset({"I1.8"})))
    assert record.cases[0].outcome == "skip" and "not marked scratch" in record.cases[0].reason
    assert fake.documents == {}


def test_ingest_off_on_a_scratch_target_probes_with_a_dry_run_only(start, tmp_path):
    fake, target = start(ingest=False)
    record, _ = run_suite(target, RunOptions(tmp_path / "runs", only=frozenset({"I1.8"})))
    assert record.cases[0].outcome == "pass" and fake.documents == {}


def test_every_case_that_writes_is_unreachable_without_a_scratch_namespace(start, tmp_path):
    """A provider that says supports.ingest is false can still be sent every case: none writes."""
    fake, target = start(ingest=False, scratch=False)
    record, _ = run_suite(target, RunOptions(tmp_path / "runs"))
    assert fake.documents == {} and record.summary["fail"] == 0
    assert len(record.cases) == len(load_suite("contract"))


def test_a_sweep_that_cannot_delete_stops_the_run(start, tmp_path, monkeypatch):
    fake, target = start()
    spec = DocSpec("citelab-old-1", body_text("T", "P."), ("citelab",), "2026-01-01")
    from citelab.clients import Clients

    reply = Clients(target).ingest.request(
        "PUT", "/v1/documents/citelab-old-1", json.dumps(spec.body()).encode()
    )
    assert reply.status == 200
    monkeypatch.setattr(Scratch, "_delete_unrouted", lambda self, ident: False)
    with pytest.raises(RunError, match="sweep could not delete: citelab-old-1"):
        run_suite(target, RunOptions(tmp_path / "runs", only=frozenset({"B1.1"})))


def test_a_provider_version_with_hostile_text_is_cleaned_in_the_record(start, tmp_path):
    fake, target = start(provider_version="1.0\n<script>alert(1)</script>" + "x" * 500)
    record, path = run_suite(target, RunOptions(tmp_path / "runs", only=frozenset({"B1.1"})))
    version = record.provider["version"]
    assert version == sanitize_reason(version) and len(version) <= 64 and "\n" not in version
    assert "\n<script" not in path.read_text()
