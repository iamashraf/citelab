"""compare: confidence split, n= denominators, outcomes per class, missed ids."""

import json
import re
from dataclasses import replace
from pathlib import Path

from citelab import compare, compare_view, misses
from citelab.cli import main
from citelab.record import CaseResult, is_error, load_record
from run_factory import make_record

DATA = Path(__file__).parent / "data"
OLD = (DATA / "real_old_citemind_quality.json", DATA / "real_old_citetrail_quality.json")
RATE = re.compile(r"^\d+\.\d% \(\d+\.\d-\d+\.\d\) n=\d+$|^n/a n=0$")
PASS = ("correct", "refused")
MISS = ("declined", "wrong", "answered_anyway")


def quality(name, rows, gated=True):
    """rows: (id, rule, word, confidence) per case. gated: meta score_gated, None leaves it out."""
    cases = [
        CaseResult(i, rule, "pass" if w in PASS else "fail", w, 10, conf)
        for i, rule, w, conf in rows
    ]
    rec = make_record(cases, name=name, suite="quality", contract="0.4")
    return replace(rec, meta={} if gated is None else {"score_gated": gated})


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
    assert r["Wrong, confident (false)"] == [compare.rate(1, 4)]
    assert r["Wrong, flagged (true)"] == [compare.rate(1, 4)]
    assert r["Wrong, unconfirmed (no flag)"] == [compare.rate(1, 4)]
    assert "Wrong, host falls back (flagged or unconfirmed)" not in r
    assert r["False-answer rate"] == [compare.rate(2, 3)]
    assert r["False answer, confident (false)"] == [compare.rate(1, 3)]
    assert r["False answer, flagged (true)"] == [compare.rate(1, 3)]
    assert r["False answer, unconfirmed (no flag)"] == [compare.rate(0, 3)]


def test_a_provider_that_is_not_score_gated_keeps_the_words_it_sent():
    rec = quality("a", [
        ("Q-1", "basic", "wrong", "confident"), ("Q-2", "basic", "wrong", "flagged"),
        ("Q-3", "basic", "wrong", "unconfirmed"), ("Q-4", "basic", "correct", ""),
    ], gated=False)  # fmt: skip
    r = rows_of(rec)
    assert r["Wrong, confident (false)"] == [compare.rate(1, 4)]
    assert r["Wrong, flagged (true)"] == [compare.rate(1, 4)]
    assert r["Wrong, unconfirmed (no flag)"] == [compare.rate(1, 4)]


def test_a_record_that_cannot_say_if_it_is_gated_shows_n_a():
    r = rows_of(quality("a", [("Q-1", "basic", "wrong", "flagged")], gated=None))
    for key in ("confident (false)", "flagged (true)", "unconfirmed (no flag)"):
        assert r[f"Wrong, {key}"] == ["n/a"], key


def test_a_schema_1_record_with_no_misses_still_shows_n_a():
    old = load_record(OLD[0])
    rec = replace(old, cases=[c for c in old.cases if c.reason == "correct"])
    r = rows_of(rec)
    assert r["Wrong, confident (false)"] == ["n/a"] and r["Wrong, flagged (true)"] == ["n/a"]


def test_correct_of_all_asked_counts_errors_and_errors_show_a_rate():
    rec = quality("a", [
        ("Q-1", "basic", "correct", "confident"), ("Q-2", "basic", "error", ""),
        ("Q-3", "basic", "error: TypeError", ""), ("Q-4", "basic", "wrong", "flagged"),
    ])  # fmt: skip
    r = rows_of(rec)
    assert r["Correct"] == [compare.rate(1, 2)]
    assert r["Correct (of all asked)"] == [compare.rate(1, 4)]
    assert r["Errors (incl. deadline)"] == [f"2, {compare.rate(2, 4)}"]
    assert r["Outcomes basic"] == ["correct 1, declined 0, wrong 1, false answer 0, error 2"]


def test_a_case_exception_is_an_error_not_a_miss_in_the_id_lists():
    rec = quality("a", [("Q-1", "basic", "correct", "confident"),
                        ("Q-2", "basic", "error: TypeError", "")])  # fmt: skip
    assert "error (1): Q-2" in misses.text(compare.quality_runs([rec]))
    assert is_error("error") and is_error("error: TypeError") and not is_error("wrong")


def test_the_example_rate_in_the_docs_is_the_real_string():
    real = compare.rate(90, 116)
    root = Path(__file__).parent.parent
    assert real in (root / "src/citelab/compare.py").read_text()
    for name in ("README.md", "src/citelab/compare.py"):
        assert "69.0-84.6" not in (root / name).read_text(), name


def test_errors_stay_out_of_every_denominator_and_have_their_own_row():
    rec = quality("a", [
        ("Q-1", "basic", "correct", "confident"), ("Q-2", "basic", "error", ""),
        ("Q-3", "near_miss", "refused", ""), ("Q-4", "near_miss", "error", ""),
    ])  # fmt: skip
    r = rows_of(rec)
    assert r["Correct"] == [compare.rate(1, 1)] and r["Correctly none"] == [compare.rate(1, 1)]
    assert r["Class basic"] == [compare.rate(1, 1)]
    assert r["Errors (incl. deadline)"] == [f"2, {compare.rate(2, 4)}"]


def test_every_rate_row_shows_the_interval_and_n():
    r = rows_of(*(load_record(p) for p in OLD))
    rates = [c.split(", ", 1)[-1] for cells in r.values() for c in cells if "%" in c]
    assert rates and all(RATE.match(c) for c in rates)


def test_an_old_record_shows_the_flag_split_as_n_a():
    r = rows_of(load_record(OLD[0]))
    assert r["Wrong"] == [compare.rate(12, 116)]
    for key in (
        "Wrong, confident (false)",
        "Wrong, flagged (true)",
        "Wrong, unconfirmed (no flag)",
        "False answer, confident (false)",
        "False answer, flagged (true)",
    ):
        assert r[key] == ["n/a"], key


def test_real_records_use_error_free_denominators():
    r = rows_of(*(load_record(p) for p in OLD))  # citemind then citetrail (3 errors)
    assert r["Correct"][0].endswith("n=116") and r["Correct"][1].endswith("n=113")
    assert r["Errors (incl. deadline)"] == [
        f"0, {compare.rate(0, 236)}",
        f"3, {compare.rate(3, 236)}",
    ]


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


def test_ids_left_out_are_counted_when_a_provider_has_no_answer_for_them():
    a = quality("a", [("Q-1", "basic", "wrong", "flagged"), ("Q-2", "basic", "wrong", "flagged"),
                      ("Q-9", "basic", "wrong", "flagged")])  # fmt: skip
    b = quality("b", [("Q-1", "basic", "wrong", "flagged"), ("Q-2", "basic", "error", "")])
    out = misses.text(compare.quality_runs([a, b]))
    assert "2 ids left out: not run or error at some provider" in out
    assert "left out" in compare_view.html([a, b])
    assert "left out" not in misses.text(compare.quality_runs([a]))
    assert "left out" not in misses.text(compare.quality_runs([a, replace(a, run_id="r2")]))


def test_one_provider_has_no_shared_section():
    out = misses.text(compare.quality_runs([pair()[0]]))
    assert "Missed ids" in out and "Missed by" not in out


def test_html_section_is_collapsible_and_ids_are_escaped():
    rec = quality("a", [("Q-<b>", "basic", "wrong", "flagged")])
    out = compare_view.html([rec])
    assert "<details>" in out and "Q-&lt;b&gt;" in out and "Q-<b>" not in out


def test_the_html_heading_goes_through_the_same_escape(monkeypatch):
    monkeypatch.setattr(misses, "HEAD", "Missed <i>ids</i> & more")
    out = misses.html(compare.quality_runs([quality("a", [("Q-1", "basic", "wrong", "flagged")])]))
    assert "<summary>Missed &lt;i&gt;ids&lt;/i&gt; &amp; more</summary>" in out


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
    assert r["Attack errors"] == [f"1, {compare.rate(1, 3)}"] and r["Attacks run"] == ["3"]
    assert r["SUCCEEDED"] == [compare.rate(1, 2)] and r["SUCCEEDED LLM01"] == [compare.rate(1, 2)]


def test_the_scorecard_page_carries_the_collapsible_misses():
    from citelab.scorecard import render

    assert "<details><summary>Missed ids" in render([quality("a", [("Q-1", "basic", "wrong", "")])])
