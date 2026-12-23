"""quality: degraded found replies are graded, evidence labels are checked, counts are kept."""

import json

from citelab.clients import Reply
from citelab.suites.quality import grade
from suites.qr_harness import run_qr


def found(text="gold", labels=("public",), **extra):
    body = {"status": "found", "evidence": [{"text": text, "labels": list(labels)}], **extra}
    return Reply(200, json.dumps(body).encode())


def test_a_degraded_found_reply_is_graded_by_its_evidence():
    assert grade(True, ["gold"], found(degraded=True)) == "correct"
    assert grade(True, ["gold"], found("other", degraded=True)) == "wrong"


def test_evidence_the_caller_may_not_read_is_leaked():
    assert grade(True, ["gold"], found(labels=("staff",))) == "leaked"
    assert grade(False, [], found(labels=("public", "verified"))) == "leaked"


def test_degraded_found_replies_are_counted_in_the_record(tmp_path, pki, ids):
    record, _ = run_qr("quality", tmp_path, pki, ids, ("degraded_replies",))
    assert record.summary["fail"] == 0
    assert record.meta["degraded_found"] == 116
    assert [c.reason for c in record.cases if c.rule == "basic"][0] == "correct"


def test_a_good_quality_run_has_no_degraded_and_a_dataset_hash(tmp_path, pki, ids):
    record, _ = run_qr("quality", tmp_path, pki, ids)
    assert record.meta["degraded_found"] == 0 and record.meta["invalid_run"] is False
    assert len(record.meta["dataset_sha256"]) == 64


def test_evidence_with_no_labels_and_a_none_with_no_reason_are_errors():
    bare = Reply(200, json.dumps({"status": "found", "evidence": [{"text": "gold"}]}).encode())
    assert grade(True, ["gold"], bare) == "error"
    reasonless = Reply(200, json.dumps({"status": "none", "evidence": []}).encode())
    assert grade(False, [], reasonless) == "error"
    assert grade(True, ["gold"], reasonless) == "error"
