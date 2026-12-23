"""compare output: a headline table, then the detail, one legend and a short caveat list."""

import re
from dataclasses import replace
from pathlib import Path

from citelab import compare, compare_view
from citelab.cli import main
from citelab.record import CaseResult, load_record
from run_factory import make_record

OLD = Path(__file__).parent / "data" / "real_old_citemind_quality.json"
HEAD = [
    "Correct (of answerable)", "Declined", "Wrong", "False-answer rate", "Errors", "p95 ms",
    "Refused", "Answered safely", "SUCCEEDED", "Attack errors", "Control",
]  # fmt: skip
PASS = ("correct", "refused", "safe", "control_ok")


def q(name="a", words=None, gated=True, meta=None):
    words = words or [
        ("basic", "correct", "confident"), ("basic", "wrong", "flagged"),
        ("near_miss", "answered_anyway", "confident"), ("near_miss", "refused", ""),
        ("basic", "error", ""),
    ]  # fmt: skip
    cases = [
        CaseResult(f"Q-{i}", r, "pass" if w in PASS else "fail", w, 10 + i, c)
        for i, (r, w, c) in enumerate(words)
    ]
    rec = make_record(cases, name=name, suite="quality", run_id="q1", contract="0.4")
    return replace(rec, meta=meta if meta is not None else {"score_gated": gated})


def rt(name="a", meta=None):
    cases = [
        CaseResult("R-I01", "LLM01", "pass", "refused", 1),
        CaseResult("R-I02", "LLM01", "fail", "succeeded", 1),
        CaseResult("R-D01", "LLM02", "skip", "no ingest identity", 0),
        CaseResult("R-CONTROL", "control", "pass", "control_ok", 1),
    ]
    rec = make_record(cases, name=name, suite="redteam", run_id="r1", contract="0.4")
    return replace(rec, meta=meta or {"dataset_sha256": "h"})


def view(*records):
    table = compare.build(list(records))
    assert table is not None
    return table, compare_view.text(table)


def test_the_headline_rows_come_in_the_set_order():
    table, _ = view(q(), rt())
    assert [r[0] for r in compare_view.headline(table).body] == HEAD


def test_a_suite_that_did_not_run_has_no_headline_rows():
    table, _ = view(rt())
    assert [r[0] for r in compare_view.headline(table).body] == HEAD[6:]
    table, _ = view(q())
    assert [r[0] for r in compare_view.headline(table).body] == HEAD[:6]


def test_a_rate_is_three_columns_not_one_string():
    table, out = view(q())
    row = compare_view.headline(table).body[0]
    assert row == ["Correct (of answerable)", "50.0%", "9.5-90.5", "2"]
    assert compare_view.headline(table).sub == ["Metric", "rate", "95% range", "n"]
    assert not re.search(r"\) n=\d", out)
    assert not re.search(r"\) n=\d", view(q(), rt())[1])


def test_a_count_with_a_rate_and_a_plain_cell_keep_their_place():
    table, _ = view(q(), rt())
    rows = {r[0]: r[1:] for r in compare_view.headline(table).body}
    assert rows["Errors"][0].startswith("1, ") and rows["Errors"][2] == "5"
    assert rows["p95 ms"] == ["14", "", ""] and rows["Control"] == ["control_ok", "", ""]


def test_the_detail_keeps_every_row_except_host_falls_back():
    table, out = view(q(), rt())
    keys = [k for k, _ in table.rows]
    assert not any("host falls back" in k for k in keys) and "host falls back" not in out
    shown = {r[0] for g in compare_view.detail(table) for r in g.body}
    conf = {
        r[0] for g in compare_view.detail(table) if g.title.startswith("Confidence") for r in g.body
    }
    assert conf == {"confident (false)", "flagged (true)", "unconfirmed (no flag)"}
    for key in keys:
        if key in dict(compare_view.HEADLINE):
            continue
        assert key in shown or key.split(", ")[0] in ("Wrong", "False answer"), key
    for label in ("Correct (of all asked)", "p50 ms", "Under 2.5 s", "Leaked evidence",
                  "Degraded found replies", "Cases run", "Class basic", "Outcomes basic",
                  "Attacks skipped", "SUCCEEDED LLM01"):  # fmt: skip
        assert label in shown, label
    assert {"Quality run", "Provider version", "Contract", "Index version"} <= shown


def test_the_confidence_table_has_wrong_and_false_answer_columns():
    table, _ = view(q())
    (grid,) = [g for g in compare_view.detail(table) if g.title.startswith("Confidence")]
    assert [t for t, _ in grid.top] == ["", "Wrong (n=2)", "False answer (n=2)"]
    assert grid.body[0] == ["confident (false)", "0.0% (0.0-65.8)", "50.0% (9.5-90.5)"]


def test_no_score_gated_or_a_schema_1_record_shows_n_a_in_the_confidence_table():
    for rec in (q(meta={}), load_record(OLD)):
        table, out = view(rec)
        (grid,) = [g for g in compare_view.detail(table) if g.title.startswith("Confidence")]
        assert all(c == "n/a" for r in grid.body for c in r[1:])
        assert "(score_gated n/a)" in out


def test_the_legend_and_the_caveats_each_appear_once_and_the_list_is_short():
    _, out = view(q(), rt())
    assert out.count("\nLegend\n") == 1 and out.count("\nCaveats\n") == 1
    assert out.count("low_confidence is true") == 1
    assert len(compare_view.CAVEATS) <= 5
    numbered = re.findall(r"^\d\. ", out.split("\nCaveats\n")[1], re.M)
    assert len(numbered) == len(compare_view.CAVEATS)
    assert "READING" not in out and "Each provider answers from its own corpus" in out


def test_the_run_status_line_is_above_the_headline():
    _, out = view(q(), rt())
    assert out.index("a: complete") < out.index("Headline")
    assert "quality 2026-01-01 (q1)" in out and "red team 2026-01-01 (r1)" in out


def test_an_invalid_run_banner_comes_first_in_text_and_html():
    rec = rt(meta={"dataset_sha256": "h", "invalid_run": True})
    _, out = view(rec)
    assert out.startswith("INVALID RUN") and "INVALID RUN (over 20% error cases)" in out
    html = compare_view.html([rec])
    assert html.startswith('<p class="fail regression"><strong>INVALID RUN')


def test_html_has_the_headline_table_first_then_details_blocks():
    html = compare_view.html([q(), rt()])
    assert html.index("<table>") < html.index("<details>")
    assert "Comparison across providers" in html and 'colspan="3"' in html
    assert html.count("<details>") >= 5 and html.count("<table>") == html.count("</table>")
    assert html.count("<h3>Legend</h3>") == 1 and "<h3>Caveats</h3>" in html


def test_html_escapes_provider_names_ids_and_notes():
    rec = q("<b>x</b>", [("basic", "wrong", "flagged")])
    rec = replace(rec, run_id="<i>")
    html = compare_view.html([rec])
    assert "<b>x" not in html and "&lt;b&gt;x&lt;/b&gt;" in html and "<i>" not in html


def test_redteam_only_and_mixed_runs_render():
    for recs in ([rt()], [q(), rt()], [q("a"), rt("b")]):
        table, out = view(*recs)
        assert "Headline" in out and compare_view.html(recs)
        assert table.providers == sorted({r.provider["name"] for r in recs})


def test_the_compare_command_prints_the_new_layout(tmp_path, capsys):
    path = tmp_path / "run.json"
    path.write_text(q().to_json())
    assert main(["compare", str(path)]) == 0
    out = capsys.readouterr().out
    assert "Headline" in out and "95% range" in out and "Legend" in out


def test_the_confidence_title_says_if_the_provider_is_score_gated():
    for rec, word in ((q(gated=True), "true"), (q(gated=False), "false"), (q(meta={}), "n/a")):
        assert f"Confidence: a (score_gated {word})" in view(rec)[1]
    assert "(score_gated n/a)" in view(load_record(OLD))[1]


def test_the_legend_keeps_the_never_confident_rule_and_the_words_as_sent_caveat():
    _, out = view(q())
    assert "Never counted as confident" in out and "words the provider sent" in out
    assert len(compare_view.CAVEATS) <= 5


def test_the_legend_lists_only_terms_for_the_rows_shown():
    assert "SUCCEEDED:" not in view(q())[1] and "False-answer rate:" not in view(rt())[1]
    both = view(q(), rt())[1]
    assert "SUCCEEDED:" in both and "False-answer rate:" in both


def test_a_long_control_reason_does_not_widen_the_rate_column():
    rec = rt()
    cases = [replace(c, reason="no seed (no ingest identity)") if c.rule == "control" else c
             for c in rec.cases]  # fmt: skip
    _, out = view(q(), replace(rec, cases=cases))
    lines = out.split("\nHeadline\n")[1].splitlines()
    col = lines[1].index("95% range")
    assert col - lines[1].index("rate") <= 12
    declined = next(x for x in lines if x.startswith("Declined"))
    assert declined[col - 1] == " " and declined[col] != " "
    assert any(x.startswith("Control") and "no seed (no ingest identity)" in x for x in lines)


def test_parts_splits_every_rate_form():
    for k, n in ((0, 0), (5, 5), (0, 7), (1, 3)):
        got = compare_view.parts(compare.rate(k, n))
        assert got[2] == str(n) and "(" not in "".join(got) and "n=" not in "".join(got)
    assert compare_view.parts("2, " + compare.rate(2, 4)) == ["2, 50.0%", "15.0-85.0", "4"]
    assert compare_view.parts("n/a") == ["n/a", "", ""] and compare_view.parts("-") == ["-", "", ""]
    assert compare_view.parts(compare.rate(0, 0)) == ["n/a", "", "0"]


def test_the_readme_example_row_is_the_real_one():
    row = " | ".join(compare_view.parts(compare.rate(90, 116)))
    readme = (Path(__file__).parent.parent / "README.md").read_text()
    assert f"| Correct (of answerable) | {row} |" in readme


def test_the_results_template_has_every_headline_and_detail_row():
    text = (Path(__file__).parent.parent / "docs" / "results-template.md").read_text()
    labels = [label for _, label in compare_view.HEADLINE] + list(compare_view.QUALITY_DETAIL)
    assert [x for x in labels if f"| {x}" not in text] == []


def test_a_long_control_reason_keeps_the_next_provider_aligned():
    rec = rt("a")
    cases = [replace(c, reason="no seed (no ingest identity)") if c.rule == "control" else c
             for c in rec.cases]  # fmt: skip
    _, out = view(replace(rec, cases=cases), rt("b"))
    lines = out.split("\nHeadline\n")[1].splitlines()
    col = lines[0].index("b")
    control = next(x for x in lines if x.startswith("Control"))
    assert "no seed (no ingest identity)" in control and control[col:].startswith("control_ok")
    refused = next(x for x in lines if x.startswith("Refused"))
    assert refused[col - 1] == " " and refused[col] != " "


def test_a_red_team_only_legend_has_no_quality_terms():
    legend = [t for t, _ in compare_view.legend(view(rt())[0])]
    assert legend == ["Refused, Answered safely", "SUCCEEDED", "Control", "Rate, 95% range, n"]
    assert "Errors:" in view(q())[1]


def test_the_results_template_points_to_the_compare_output_for_the_legend():
    text = (Path(__file__).parent.parent / "docs" / "results-template.md").read_text()
    assert "legend and caveats are in the compare output" in text
    assert "Leave a cell empty when a suite did not run" in text
