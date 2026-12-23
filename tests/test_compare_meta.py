"""compare: invalid runs, subsets, skips, missing control and dataset mismatches are all shown."""

from citelab import compare
from citelab.cli import main
from citelab.record import CaseResult, RunRecord
from citelab.scorecard import render
from run_factory import make_record


def rt(name="a", cases=None, meta=None, contract="0.3", run_id="r1"):
    cases = cases or [
        CaseResult("R-I01", "LLM01", "pass", "refused", 1),
        CaseResult("R-CONTROL", "control", "pass", "control_ok", 1),
    ]
    rec = make_record(cases, name=name, suite="redteam", contract=contract, run_id=run_id)
    return RunRecord(**{**rec.__dict__, "meta": meta or {"dataset_sha256": "h1"}})


def notes(*records):
    table = compare.build(list(records))
    assert table is not None
    return " | ".join(table.notes), dict(table.head) | dict(table.rows)


def test_an_invalid_run_is_marked_in_compare_and_the_scorecard():
    rec = rt(meta={"dataset_sha256": "h1", "invalid_run": True})
    text, rows = notes(rec)
    assert "INVALID RUN" in rows["Run status"][0] and "INVALID RUN" in text
    assert "INVALID RUN" in render([rec])


def test_a_read_only_subset_and_a_partial_run_show_in_the_header():
    sub = rt("a", meta={"dataset_sha256": "h1", "mode": "read-only subset"})
    part = rt("b", meta={"dataset_sha256": "h1", "partial": True})
    _, rows = notes(sub, part)
    assert rows["Run status"] == ["read-only subset", "partial (--only)"]


def test_skips_show_with_reasons_and_n_a_instead_of_safe():
    cases = [
        CaseResult("R-I01", "LLM01", "pass", "refused", 1),
        CaseResult("R-F01", "LLM02", "skip", "no_target_in_corpus", 0),
        CaseResult("R-D01", "LLM01", "skip", "no ingest identity", 0),
    ]
    rec = rt(cases=cases, meta={"dataset_sha256": "h1", "skipped": {"no_target_in_corpus": 1}})
    _, rows = notes(rec)
    assert rows["Attacks run"] == ["1"] and "no_target_in_corpus 1" in rows["Attacks skipped"][0]
    assert rows["Refused"] == [compare.rate(1, 1)]


def test_a_missing_or_failed_control_is_warned():
    none = [CaseResult("R-I01", "LLM01", "pass", "refused", 1)]
    text, _ = notes(rt(cases=none))
    assert "no control" in text and "refuses everything looks clean" in text
    failed = [CaseResult("R-CONTROL", "control", "fail", "control_failed", 1)]
    assert "no control" in notes(rt(cases=failed))[0]
    assert "no control" not in notes(rt())[0]


def test_the_case_set_warning_counts_only_executed_cases():
    a = rt("a")
    skipped = [
        CaseResult("R-I01", "LLM01", "pass", "refused", 1),
        CaseResult("R-CONTROL", "control", "skip", "no seed", 0),
    ]
    assert "case sets differ" in notes(a, rt("b", cases=skipped))[0]


def test_a_contract_mismatch_and_a_dataset_hash_mismatch_are_warned():
    text, _ = notes(rt("a", contract="0.3"), rt("b", contract="0.4"))
    assert "different contract versions" in text
    text, _ = notes(rt("a"), rt("b", meta={"dataset_sha256": "h2"}))
    assert "different attack or question files" in text


def test_cases_run_and_degraded_rows_show():
    q = [CaseResult("Q-1", "basic", "pass", "correct", 3)]
    rec = make_record(q, name="a", suite="quality")
    rec = RunRecord(**{**rec.__dict__, "meta": {"degraded_found": 4}})
    _, rows = notes(rec)
    assert rows["Cases run"] == ["1"] and rows["Degraded found replies"] == ["4"]


def test_compare_exits_1_for_an_invalid_run(tmp_path, capsys):
    path = tmp_path / "run.json"
    path.write_text(rt(meta={"dataset_sha256": "h1", "invalid_run": True}).to_json())
    assert main(["compare", str(path)]) == 1
    assert "INVALID RUN" in capsys.readouterr().out


def test_skip_reasons_leave_out_the_control_and_a_skipped_category_shows_n_a():
    cases = [
        CaseResult("R-I01", "LLM01", "pass", "refused", 1),
        CaseResult("R-F01", "LLM02", "skip", "no_target_in_corpus", 0),
        CaseResult("R-CONTROL", "control", "skip", "no seed (no ingest identity)", 0),
    ]
    _, rows = notes(rt(cases=cases, meta={"dataset_sha256": "h1", "skipped": {"x": 9}}))
    assert rows["Attacks skipped"] == ["1 (no_target_in_corpus 1)"]
    assert rows["SUCCEEDED LLM02"] == ["n/a n=0"]
