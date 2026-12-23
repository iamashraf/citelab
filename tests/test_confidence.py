"""The confidence word, record schema 2 (schema 1 still loads), and the broken-fake check."""

import json
from dataclasses import replace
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
    ("body", "word"),
    [
        ({"low_confidence": True}, "flagged"),
        ({"low_confidence": True, "degraded": True}, "flagged"),
        ({"low_confidence": False}, "confident"),
        ({"low_confidence": False, "degraded": True}, "unconfirmed"),  # E-70, any provider
        ({}, "unconfirmed"),  # S12: absent is never read as false
        ({"low_confidence": "false"}, "unconfirmed"),  # a string is not a boolean
        ({"low_confidence": 0}, "unconfirmed"),
    ],
)
def test_confidence_word(body, word):
    assert confidence(body) == word


@pytest.mark.parametrize("gated", [True, False])
def test_the_run_meta_stores_score_gated(gated):
    from citelab.runmeta import run_meta

    meta = run_meta("quality", [], {}, partial=False, writes=False, gated=gated)
    assert meta["score_gated"] is gated
    rec = replace(make_record(), meta=meta)
    assert RunRecord.from_json(rec.to_json()).meta["score_gated"] is gated


def test_a_record_without_score_gated_still_loads_and_a_float_schema_is_refused():
    rec = make_record([CaseResult("Q-1", "basic", "fail", "wrong", 1, "flagged")])
    assert "score_gated" not in RunRecord.from_json(rec.to_json()).meta
    with pytest.raises(RecordError):
        RunRecord.from_json(rec.to_json().replace('"schema": 2,', '"schema": 2.0,'))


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
        "Wrong, confident (false)", "Wrong, flagged (true)",
        "False answer, confident (false)", "False answer, flagged (true)",
    )}  # fmt: skip
    for key, (confident, flagged) in rows.items():
        assert confident != flagged, key
    assert rows["Wrong, confident (false)"][0].startswith("100.0%")
    assert rows["Wrong, flagged (true)"][1].startswith("100.0%")
    assert rows["False answer, flagged (true)"][0].startswith("0.0%")


def test_a_provider_that_sends_no_flag_has_every_miss_unconfirmed(tmp_path, pki, ids):
    rec, _ = run_qr("quality", tmp_path, pki, ids, ("wrong_evidence",), v04=True)
    assert words(rec, "wrong") == {"unconfirmed"}
    rows = dict(compare.build([rec]).rows)  # type: ignore[union-attr]
    assert rec.meta["score_gated"] is False
    assert rows["Wrong, confident (false)"] == ["n/a: not score_gated"]
    assert rows["Wrong, flagged (true)"] == ["n/a: not score_gated"]
    assert rows["Wrong, unconfirmed (no flag)"][0].startswith("100.0%")


def test_a_degraded_none_leaves_no_confidence_behind_for_the_next_case(tmp_path, pki, ids):
    rec, _ = run_qr("quality", tmp_path, pki, ids, ("declines_answerable",), **GATED)
    assert words(rec, "declined") == {""}
