import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from citelab import record as rec
from citelab.record import CaseResult, RecordError, RunRecord, RunWriter, load_record
from run_factory import case, make_record


def fixed_now() -> datetime:
    return datetime(2026, 3, 4, 5, 6, 7, tzinfo=UTC)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("ok: a=1, b<2 (x)_y.z-w", "ok: a=1, b<2 (x)_y.z-w"),
        ("line\nbreak\ttab\x00nul", "line?break?tab?nul"),
        ("em\N{EM DASH}dash", "em?dash"),
        ("caf\xe9 \N{CJK UNIFIED IDEOGRAPH-65E5}", "caf? ?"),
        ("<script>alert('x')</script>", "<script>alert(?x?)</script>"),
        ("", ""),
    ],
)
def test_sanitize_reason(raw, expected):
    assert rec.sanitize_reason(raw) == expected


def test_sanitize_reason_cuts_long_text():
    assert len(rec.sanitize_reason("a" * 5000)) == rec.REASON_MAX


def test_case_result_sanitizes_its_reason():
    assert case("I1.1", "fail", "secret\ntext").reason == "secret?text"


@pytest.mark.parametrize(
    "bad",
    [
        {"outcome": "maybe"},
        {"outcome": "PASS"},
        {"ms": -1},
        {"ms": 1.5},
        {"ms": True},
        {"id": 3},
        {"reason": None},
    ],
)
def test_case_result_rejects(bad):
    fields = {"id": "I1.1", "rule": "I1", "outcome": "pass", "reason": "", "ms": 1} | bad
    with pytest.raises(RecordError):
        CaseResult(**fields)


def test_round_trip_and_summary():
    r = make_record([case("I1.1"), case("I1.2", "skip", "no log"), case("I2.1", "fail", "x")])
    assert RunRecord.from_json(r.to_json()) == r
    assert r.summary == {"pass": 1, "fail": 1, "skip": 1}


def mutate(**changes):
    data = json.loads(make_record().to_json()) | changes
    return json.dumps(data)


@pytest.mark.parametrize(
    "text",
    [
        "{not json",
        "[]",
        mutate(schema=3),
        mutate(schema="1"),
        mutate(schema=True),
        mutate(run_id=5),
        mutate(started="yesterday"),
        mutate(provider={"name": "x"}),
        mutate(provider={"name": "x", "version": 1, "index_version": "i"}),
        mutate(scratch={"swept": "0", "tombstones": 0, "leftovers": []}),
        mutate(scratch={"swept": True, "tombstones": 0, "leftovers": []}),
        mutate(scratch={"swept": 0, "tombstones": 0, "leftovers": [1]}),
        mutate(cases="none"),
        mutate(cases=[{"id": "I1.1"}]),
        mutate(cases=[{"id": "I1.1", "rule": "I1", "outcome": "x", "reason": "", "ms": 1}]),
    ],
)
def test_from_json_rejects(text):
    with pytest.raises(RecordError):
        RunRecord.from_json(text)


def test_error_message_has_no_value():
    with pytest.raises(RecordError) as err:
        RunRecord.from_json(mutate(run_id="LEAK-ME", schema=9))
    assert "LEAK-ME" not in str(err.value)


def test_writer_directory_name(tmp_path):
    w = RunWriter(tmp_path, "r1", "My Prov/x", "context", fixed_now)
    assert w.dir == tmp_path / "20260304T050607-my-prov-x-context-r1"
    assert w.dir.is_dir()


def test_writer_refuses_existing_dir_but_two_runs_in_one_second_coexist(tmp_path):
    first = RunWriter(tmp_path, "r1", "p", "s", fixed_now)
    with pytest.raises(RecordError, match="run folder"):
        RunWriter(tmp_path, "r1", "p", "s", fixed_now)
    assert RunWriter(tmp_path, "r2", "p", "s", fixed_now).dir != first.dir


def test_partial_results_survive_without_finish(tmp_path):
    w = RunWriter(tmp_path, "r1", "p", "s", fixed_now)
    w.append_case(case("I1.1"))
    w.append_case(case("I2.1", "fail", "x"))
    lines = (w.dir / "cases.jsonl").read_text().splitlines()
    assert [json.loads(line)["id"] for line in lines] == ["I1.1", "I2.1"]
    assert not (w.dir / "run.json").exists()


def test_append_case_fsyncs(tmp_path, monkeypatch):
    calls = []
    real = os.fsync

    def counting(fd):
        calls.append(fd)
        real(fd)

    monkeypatch.setattr(os, "fsync", counting)
    w = RunWriter(tmp_path, "r1", "p", "s", fixed_now)
    w.append_case(case("I1.1"))
    w.append_case(case("I1.2"))
    assert len(calls) == 2


def test_finish_writes_loadable_run_json_and_no_temp(tmp_path):
    w = RunWriter(tmp_path, "r1", "p", "s", fixed_now)
    r = make_record()
    path = w.finish(r)
    assert path == w.dir / "run.json"
    assert load_record(path) == r
    assert [p.name for p in w.dir.iterdir()] == ["run.json"]


def test_crash_before_replace_keeps_old_file(tmp_path, monkeypatch):
    w = RunWriter(tmp_path, "r1", "p", "s", fixed_now)
    old = make_record(run_id="old")
    path = w.finish(old)

    def boom(src, dst):
        raise OSError("disk gone")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="disk gone"):
        w.finish(make_record(run_id="new"))
    assert load_record(path) == old
    assert [p.name for p in w.dir.iterdir()] == ["run.json"]


def test_load_record_missing_file(tmp_path):
    with pytest.raises(RecordError):
        load_record(Path(tmp_path) / "none.json")


def test_a_run_folder_that_cannot_be_made_is_a_record_error(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(RecordError, match="run folder"):
        RunWriter(blocker / "runs", "abc123", "p", "contract")
