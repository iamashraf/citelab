from types import SimpleNamespace
from typing import Any

import pytest

from citelab.clients import Reply
from citelab.suites.base import CaseFailed
from citelab.suites.writes import evidence, note, put_withdrawn, refused, words, written


def reply(status: int, body: bytes = b"{}") -> Reply:
    return Reply(status, body)


def ctx(is_async: bool = False) -> Any:
    return SimpleNamespace(supports={"ingest_async": is_async}, run_id="abc123")


def test_written_accepts_only_200_for_a_sync_provider():
    written(ctx(), reply(200), "put")
    with pytest.raises(CaseFailed, match="put: expected 200, got 202"):
        written(ctx(), reply(202), "put")


def test_written_accepts_202_for_an_async_provider():
    written(ctx(True), reply(202), "put")
    with pytest.raises(CaseFailed):
        written(ctx(True), reply(409), "put")


def test_refused_checks_status_code_and_field():
    body = b'{"error": "stale_revision", "field": "revision"}'
    refused(reply(409, body), 409, "stale_revision", "revision")
    with pytest.raises(CaseFailed, match="error_not_withdrawn"):
        refused(reply(409, body), 409, "withdrawn")
    with pytest.raises(CaseFailed, match="field_not_text"):
        refused(reply(409, body), 409, field="text")
    with pytest.raises(CaseFailed, match="expected 422"):
        refused(reply(409, body), 422)


def test_evidence_keeps_only_objects_and_needs_a_200():
    assert evidence(reply(200, b'{"evidence": [{"a": 1}, 3]}')) == [{"a": 1}]
    assert evidence(reply(200, b'{"evidence": "x"}')) == []
    with pytest.raises(CaseFailed):
        evidence(reply(500))


def test_words_are_two_tokens_unique_to_the_run_and_tag():
    assert words(ctx(), "a") == "quasaraabc123 zephyraabc123"
    assert words(ctx(), "a") != words(ctx(), "b")


def test_put_withdrawn_removes_a_wrongly_accepted_document():
    calls = []
    fake: Any = SimpleNamespace(
        put=lambda spec: reply(200), delete=lambda ident, why: calls.append((ident, why))
    )
    spec: Any = SimpleNamespace(id="x")
    assert put_withdrawn(fake, spec).status == 200
    assert calls == [("x", "unrouted")]
    calls.clear()
    fake.put = lambda spec: reply(409)
    put_withdrawn(fake, spec)
    assert calls == []


def test_note_puts_the_terms_in_a_valid_body():
    seen = {}

    def doc(case_id, suffix, **changes):
        seen.update(changes)
        return SimpleNamespace(**changes)

    fake: Any = SimpleNamespace(doc=doc)
    note(fake, "I1.1", "foo bar", revision=2)
    assert seen["text"] == "# Probe note\n\nThe foo bar rule applies.\n"
    assert seen["revision"] == 2
