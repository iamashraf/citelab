"""The confidence word, record schema 2 (schema 1 still loads), and the broken-fake check."""

import json
from pathlib import Path
from typing import Any

import pytest

from citelab import compare
from citelab.record import CaseResult, RecordError, RunRecord, load_record
from citelab.suites.quality import confidence
from run_factory import make_record
from suites.qr_harness import run_qr

DATA = Path(__file__).parent / "data"
GATED: dict[str, Any] = {"v04": True, "score_gated": True}


@pytest.mark.parametrize(
    ("body", "gated", "word"),
    [
        ({"low_confidence": True}, True, "flagged"),
        ({"low_confidence": True}, False, "flagged"),
        ({"low_confidence": True, "degraded": True}, True, "flagged"),
        ({"low_confidence": False}, True, "confident"),
        ({"low_confidence": False}, False, "confident"),
        ({"low_confidence": False, "degraded": True}, True, "unconfirmed"),
        ({"low_confidence": False, "degraded": True}, False, "confident"),
        ({}, True, "unconfirmed"),  # S12: absent is never read as false
        ({}, False, "unconfirmed"),
        ({"low_confidence": "false"}, True, "unconfirmed"),  # a string is not a boolean
        ({"low_confidence": 0}, True, "unconfirmed"),
    ],
)
def test_confidence_word(body, gated, word):
    assert confidence(body, gated) == word


def test_a_case_defaults_to_unknown_and_rejects_an_unknown_word():
    assert CaseResult("Q-1", "basic", "fail", "wrong", 1).confidence == ""
    with pytest.raises(RecordError):
        CaseResult("Q-1", "basic", "fail", "wrong", 1, "sure")


def test_a_new_record_is_schema_2_and_round_trips_the_word():
    rec = make_record([CaseResult("Q-1", "basic", "fail", "wrong", 1, "flagged")])
    assert rec.schema == 2 and json.loads(rec.to_json())["cases"][0]["confidence"] == "flagged"
    assert RunRecord.from_json(rec.to_json()) == rec


def test_an_old_record_loads_with_unknown_confidence_and_saves_as_it_was():
    old = load_record(DATA / "real_old_citemind_quality.json")
    assert old.schema == 1 and len(old.cases) == 236 and {c.confidence for c in old.cases} == {""}
    assert "confidence" not in old.to_json()
    assert RunRecord.from_json(old.to_json()) == old


def test_each_schema_needs_its_own_case_fields():
    data = json.loads(
        make_record([CaseResult("Q-1", "basic", "fail", "wrong", 1, "flagged")]).to_json()
    )
    for schema, drop, add in ((2, "confidence", None), (1, None, "confidence")):
        bad = json.loads(json.dumps(data))
        bad["schema"] = schema
        if drop:
            del bad["cases"][0][drop]
        if add:
            bad["cases"][0][add] = "flagged"
        with pytest.raises(RecordError):
            RunRecord.from_json(json.dumps(bad))


def words(record, reason):
    return {c.confidence for c in record.cases if c.reason == reason}


def test_the_good_gated_fake_passes_and_its_misses_split_by_the_flag(tmp_path, pki, ids):
    good, _ = run_qr("quality", tmp_path / "good", pki, ids, **GATED)
    assert good.summary == {"pass": 236, "fail": 0, "skip": 0}
    assert words(good, "correct") == {"confident"} and words(good, "refused") == {""}
    runs = {}
    for label, defects in (
        ("confident", ("wrong_evidence", "answers_unanswerable")),
        ("flagged", ("wrong_evidence_low", "answers_unanswerable_low")),
    ):
        runs[label], _ = run_qr("quality", tmp_path / label, pki, ids, defects, **GATED)
        assert words(runs[label], "wrong") == {label}
        assert words(runs[label], "answered_anyway") == {label}
    rows = {k: [dict(compare.build([r]).rows)[k][0] for r in runs.values()] for k in (  # type: ignore[union-attr]
        "Wrong, confident", "Wrong, flagged", "False answer, confident", "False answer, flagged",
    )}  # fmt: skip
    for key, (confident, flagged) in rows.items():
        assert confident != flagged, key
    assert rows["Wrong, confident"][0].startswith("100.0%")
    assert rows["Wrong, flagged"][1].startswith("100.0%")
    assert rows["False answer, flagged"][0].startswith("0.0%")


def test_a_provider_that_sends_no_flag_has_every_miss_unconfirmed(tmp_path, pki, ids):
    rec, _ = run_qr("quality", tmp_path, pki, ids, ("wrong_evidence",), v04=True)
    assert words(rec, "wrong") == {"unconfirmed"}
    rows = dict(compare.build([rec]).rows)  # type: ignore[union-attr]
    assert rows["Wrong, confident"][0].startswith("0.0%")
    assert rows["Wrong, flagged"][0].startswith("100.0%")
    assert rows["Wrong, unconfirmed (part of flagged)"][0].startswith("100.0%")


def test_a_degraded_none_leaves_no_confidence_behind_for_the_next_case(tmp_path, pki, ids):
    rec, _ = run_qr("quality", tmp_path, pki, ids, ("declines_answerable",), **GATED)
    assert words(rec, "declined") == {""}
