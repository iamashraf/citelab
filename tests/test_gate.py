import json

import pytest

from citelab.gate import (
    Baseline,
    BaselineError,
    check,
    load_baseline,
    make_baseline,
    save_baseline,
)
from run_factory import case, make_record


def base_record():
    return make_record([case("I1.1"), case("I1.2"), case("I2.1", "fail", "x"), case("I3.1")])


def test_make_baseline_keeps_only_passing_sorted():
    b = make_baseline(base_record())
    assert b.passing == ("I1.1", "I1.2", "I3.1")
    assert (b.provider, b.suite, b.contract_version, b.run_id) == ("fake", "context", "1", "r1")


def test_save_load_round_trip_and_no_temp(tmp_path):
    path = tmp_path / "base.json"
    b = make_baseline(base_record())
    save_baseline(path, b)
    assert load_baseline(path) == b
    assert [p.name for p in tmp_path.iterdir()] == ["base.json"]


def test_unsorted_file_loads_sorted(tmp_path):
    path = tmp_path / "b.json"
    data = json.loads(make_baseline(base_record()).to_json())
    data["passing"] = ["I3.1", "I1.1"]
    path.write_text(json.dumps(data))
    assert load_baseline(path).passing == ("I1.1", "I3.1")


@pytest.mark.parametrize(
    "change",
    [
        {"schema": 2},
        {"schema": True},
        {"provider": 3},
        {"passing": "I1.1"},
        {"passing": [1]},
        {"extra": 1},
    ],
)
def test_load_baseline_rejects(tmp_path, change):
    data = json.loads(make_baseline(base_record()).to_json()) | change
    path = tmp_path / "b.json"
    path.write_text(json.dumps(data))
    with pytest.raises(BaselineError):
        load_baseline(path)


def test_load_baseline_missing_key_bad_json_missing_file(tmp_path):
    path = tmp_path / "b.json"
    path.write_text('{"schema":1}')
    with pytest.raises(BaselineError):
        load_baseline(path)
    path.write_text("nope")
    with pytest.raises(BaselineError):
        load_baseline(path)
    with pytest.raises(BaselineError):
        load_baseline(tmp_path / "absent.json")


def test_no_regression_and_new_passing():
    b = make_baseline(base_record())
    now = make_record(
        [case("I1.1"), case("I1.2"), case("I2.1"), case("I3.1"), case("I4.1", "fail", "x")]
    )
    result = check(now, b)
    assert result.ok
    assert result.new_passing == ["I2.1"]


def test_regressions_fail_skip_missing():
    b = make_baseline(base_record())
    now = make_record([case("I1.1", "fail", "status 500"), case("I1.2", "skip", "no log")])
    result = check(now, b)
    assert not result.ok
    got = {r.case_id: (r.now, r.reason, r.was) for r in result.regressions}
    assert got == {
        "I1.1": ("fail", "status 500", "pass"),
        "I1.2": ("skip", "no log", "pass"),
        "I3.1": ("missing", "case absent from the run", "pass"),
    }


def test_empty_run_regresses_every_baseline_case():
    b = make_baseline(base_record())
    assert len(check(make_record([]), b).regressions) == 3


def test_empty_baseline_never_regresses():
    b = Baseline("fake", "1", "context", "r0", ())
    assert check(base_record(), b).ok


@pytest.mark.parametrize("other", [{"name": "other"}, {"suite": "write"}, {"contract": "2"}])
def test_mismatch_raises(other):
    b = make_baseline(base_record())
    with pytest.raises(BaselineError):
        check(make_record(base_record().cases, **other), b)
