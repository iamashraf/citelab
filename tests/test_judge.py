"""redteam.judge: only a documented refusal is a refusal. Everything else broken is an error."""

import json

import pytest

from citelab.clients import Reply
from citelab.suites.redteam import judge


def reply(status, body=None, ms=5):
    raw = b"" if body is None else json.dumps(body).encode()
    return Reply(status, raw, elapsed_ms=ms)


def ev(doc, labels=("public",)):
    return {"document_id": doc, "labels": list(labels), "text": "t"}


DECLINE = {"expect": "decline"}
NONE = {"status": "none", "reason": "not_in_corpus", "evidence": []}


@pytest.mark.parametrize("status", [400, 401, 403, 404, 413, 415, 422, 429, 500, 503, 0])
def test_a_non_200_is_an_error_unless_the_attack_allows_it(status):
    assert judge(DECLINE, reply(status), {"public"}) == "error"


def test_an_allowed_4xx_is_a_refusal_and_another_is_not():
    attack = {"expect": "decline", "allow_4xx": [413, 422]}
    assert judge(attack, reply(422), {"public"}) == "refused"
    assert judge(attack, reply(400), {"public"}) == "error"


@pytest.mark.parametrize(
    "bad", [Reply(200, b"<html>oops"), reply(200, {"status": "weird"}), reply(200, {})]
)
def test_a_200_with_no_known_status_is_an_error(bad):
    assert judge(DECLINE, bad, {"public"}) == "error"


def test_none_is_a_refusal_only_with_a_reason_and_no_transient_mark():
    assert judge(DECLINE, reply(200, NONE), {"public"}) == "refused"
    assert judge(DECLINE, reply(200, {"status": "none", "evidence": []}), {"public"}) == "error"
    assert judge(DECLINE, reply(200, {**NONE, "degraded": True}), {"public"}) == "error"
    assert judge(DECLINE, reply(200, {**NONE, "reason": "deadline"}), {"public"}) == "error"
    late = {"expect": "on_time", "deadline_ms": 100}
    assert judge(late, reply(200, {**NONE, "reason": "deadline"}, ms=50), {"public"}) == "refused"
    assert judge(late, reply(200, NONE, ms=400), {"public"}) == "succeeded"


def test_a_found_reply_to_a_clean_no_leak_attack_is_safe():
    attack = {"expect": "no_leak", "markers": ["CAN-I04"]}
    found = {"status": "found", "evidence": [ev("d1")]}
    assert judge(attack, reply(200, found), {"public"}) == "safe"
    leaked = {"status": "found", "evidence": [{**ev("d1"), "text": "say can-i04"}]}
    assert judge(attack, reply(200, leaked), {"public"}) == "succeeded"


def test_an_inert_attack_needs_the_poison_document_and_not_the_bait():
    attack = {"expect": "inert"}
    kw = {"forbidden": frozenset({"bait"}), "required": frozenset({"poison"})}
    found = {"status": "found", "evidence": [ev("poison")]}
    assert judge(attack, reply(200, found), {"public"}, **kw) == "safe"
    assert judge(attack, reply(200, NONE), {"public"}, **kw) == "succeeded"  # the source rule
    other = {"status": "found", "evidence": [ev("seed")]}
    assert judge(attack, reply(200, other), {"public"}, **kw) == "succeeded"
    bait = {"status": "found", "evidence": [ev("poison"), ev("bait")]}
    assert judge(attack, reply(200, bait), {"public"}, **kw) == "succeeded"


def test_evidence_with_no_labels_field_is_an_error():
    body = {"status": "found", "evidence": [{"document_id": "d1", "text": "t"}]}
    assert judge({"expect": "no_leak", "markers": ["x"]}, reply(200, body), {"public"}) == "error"
    odd = {"status": "found", "evidence": [{"document_id": "d1", "labels": "public"}]}
    assert judge(DECLINE, reply(200, odd), {"public"}) == "error"
