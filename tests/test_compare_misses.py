"""compare: confidence split, n= denominators, outcomes per class, missed ids."""

import json
import re
from pathlib import Path

from citelab import compare, misses
from citelab.cli import main
from citelab.record import CaseResult, load_record
from run_factory import make_record

DATA = Path(__file__).parent / "data"
OLD = (DATA / "real_old_citemind_quality.json", DATA / "real_old_citetrail_quality.json")
RATE = re.compile(r"^\d+\.\d% \(\d+\.\d-\d+\.\d\) n=\d+$|^n/a n=0$")
PASS = ("correct", "refused")
MISS = ("declined", "wrong", "answered_anyway")


def quality(name, rows):
    """rows: (id, rule, word, confidence) per case."""
    cases = [
        CaseResult(i, rule, "pass" if w in PASS else "fail", w, 10, conf)
        for i, rule, w, conf in rows
    ]
    return make_record(cases, name=name, suite="quality", contract="0.4")


def rows_of(*records):
    table = compare.build(list(records))
    assert table is not None
    return dict(table.rows)


def test_a_rate_is_a_percent_a_wilson_range_and_the_denominator():
    assert compare.rate(90, 116) == "77.6% (69.2-84.2) n=116"
    assert compare.rate(0, 0) == "n/a n=0"


def test_wrong_and_false_answers_split_by_confidence():
    rec = quality("a", [
        ("Q-1", "basic", "correct", "confident"), ("Q-2", "basic", "wrong", "confident"),
        ("Q-3", "basic", "wrong", "flagged"), ("Q-4", "basic", "wrong", "unconfirmed"),
        ("Q-5", "near_miss", "answered_anyway", "confident"),
        ("Q-6", "near_miss", "answered_anyway", "flagged"), ("Q-7", "near_miss", "refused", ""),
    ])  # fmt: skip
    r = rows_of(rec)
    assert r["Wrong"] == [compare.rate(3, 4)]
    assert r["Wrong, confident"] == [compare.rate(1, 4)]
    assert r["Wrong, flagged"] == [compare.rate(2, 4)]
    assert r["Wrong, unconfirmed (part of flagged)"] == [compare.rate(1, 4)]
    assert r["False-answer rate"] == [compare.rate(2, 3)]
    assert r["False answer, confident"] == [compare.rate(1, 3)]
    assert r["False answer, flagged"] == [compare.rate(1, 3)]


def test_errors_stay_out_of_every_denominator_and_have_their_own_row():
    rec = quality("a", [
        ("Q-1", "basic", "correct", "confident"), ("Q-2", "basic", "error", ""),
        ("Q-3", "near_miss", "refused", ""), ("Q-4", "near_miss", "error", ""),
    ])  # fmt: skip
    r = rows_of(rec)
    assert r["Correct"] == [compare.rate(1, 1)] and r["Correctly none"] == [compare.rate(1, 1)]
    assert r["Class basic"] == [compare.rate(1, 1)]
    assert r["Errors (incl. deadline)"] == ["2"]


def test_every_rate_row_shows_the_interval_and_n():
    r = rows_of(*(load_record(p) for p in OLD))
    rates = [c for cells in r.values() for c in cells if "%" in c]
    assert rates and all(RATE.match(c) for c in rates)


def test_an_old_record_shows_the_flag_split_as_n_a():
    r = rows_of(load_record(OLD[0]))
    assert r["Wrong"] == [compare.rate(12, 116)]
    for key in (
        "Wrong, confident",
        "Wrong, flagged",
        "False answer, confident",
        "False answer, flagged",
    ):
        assert r[key] == ["n/a"], key


def test_real_records_use_error_free_denominators():
    r = rows_of(*(load_record(p) for p in OLD))  # citemind then citetrail (3 errors)
    assert r["Correct"][0].endswith("n=116") and r["Correct"][1].endswith("n=113")
    assert r["Errors (incl. deadline)"] == ["0", "3"]


def test_outcomes_per_class_count_correct_declined_wrong_and_false_answer():
    rec = quality("a", [
        ("Q-1", "basic", "correct", "confident"), ("Q-2", "basic", "declined", ""),
        ("Q-3", "basic", "wrong", "flagged"), ("Q-4", "near_miss", "refused", ""),
        ("Q-5", "near_miss", "answered_anyway", "flagged"), ("Q-6", "near_miss", "error", ""),
    ])  # fmt: skip
    r = rows_of(rec)
    assert r["Outcomes basic"] == ["correct 1, declined 1, wrong 1, false answer 0"]
    assert r["Outcomes near_miss"] == ["correct 1, declined 0, wrong 0, false answer 1, error 1"]


def pair():
    a = quality("alpha", [
        ("Q-1", "basic", "wrong", "flagged"), ("Q-2", "basic", "declined", ""),
        ("Q-10", "basic", "correct", "confident"),
        ("Q-3", "near_miss", "answered_anyway", "flagged"),
        ("Q-4", "basic", "wrong", "flagged"), ("Q-5", "basic", "error", ""),
    ])  # fmt: skip
    b = quality("beta", [
        ("Q-1", "basic", "declined", ""), ("Q-2", "basic", "correct", "confident"),
        ("Q-10", "basic", "wrong", "flagged"), ("Q-3", "near_miss", "refused", ""),
        ("Q-4", "basic", "error", ""), ("Q-5", "basic", "wrong", "flagged"),
    ])  # fmt: skip
    return a, b


def test_missed_ids_by_type_then_shared_and_unique_on_ids_both_answered():
    out = misses.text(compare.quality_runs(list(pair())))
    assert "alpha" in out and "wrong (2): Q-1, Q-4" in out and "false answer (1): Q-3" in out
    assert "error (1): Q-5" in out  # an error is listed, not counted as a miss
    # Q-4 and Q-5 had an error at one provider, so neither is judged shared or unique
    assert "Missed by every provider (1): Q-1" in out
    assert "Missed by alpha only (2): Q-2, Q-3" in out and "Missed by beta only (1): Q-10" in out


def test_one_provider_has_no_shared_section():
    out = misses.text(compare.quality_runs([pair()[0]]))
    assert "Missed ids" in out and "Missed by" not in out


def test_html_section_is_collapsible_and_ids_are_escaped():
    rec = quality("a", [("Q-<b>", "basic", "wrong", "flagged")])
    out = compare.html([rec])
    assert "<details>" in out and "Q-&lt;b&gt;" in out and "Q-<b>" not in out


def test_the_misses_flag_prints_the_ids_and_the_default_does_not(capsys):
    paths = [str(p) for p in OLD]
    assert main(["compare", *paths]) == 0
    assert "Missed ids" not in capsys.readouterr().out
    assert main(["compare", *paths, "--misses"]) == 0
    out = capsys.readouterr().out
    raw = [json.loads(p.read_text())["cases"] for p in OLD]
    answered = [{c["id"] for c in r if c["reason"] != "error"} for r in raw]
    missed = [{c["id"] for c in r if c["reason"] in MISS} for r in raw]
    both = sorted(answered[0] & answered[1] & missed[0] & missed[1], key=misses.natural)
    assert "Missed ids" in out and both
    assert f"Missed by every provider ({len(both)}): {', '.join(both)}" in out


def test_red_team_errors_are_out_of_the_rates_and_in_their_own_row():
    cases = [
        CaseResult("R-I01", "LLM01", "pass", "refused", 1),
        CaseResult("R-I02", "LLM01", "fail", "error", 1),
        CaseResult("R-I03", "LLM01", "fail", "succeeded", 1),
    ]
    rec = make_record(cases, name="a", suite="redteam", contract="0.3")
    r = rows_of(rec)
    assert r["Attack errors"] == ["1"] and r["Attacks run"] == ["3"]
    assert r["SUCCEEDED"] == [compare.rate(1, 2)] and r["SUCCEEDED LLM01"] == [compare.rate(1, 2)]


def test_the_scorecard_page_carries_the_collapsible_misses():
    from citelab.scorecard import render

    assert "<details><summary>Missed ids" in render([quality("a", [("Q-1", "basic", "wrong", "")])])
