import re

import pytest

from citelab.gate import make_baseline
from citelab.scorecard import render
from run_factory import case, make_record

EVIL = "<script>alert(1)</script>&\"'"


def test_empty_list_raises():
    with pytest.raises(ValueError):
        render([])


def test_page_shape():
    html = render([make_record()])
    assert html.startswith('<!doctype html><html lang="en">')
    assert "<caption>Summary</caption>" in html
    assert "<caption>Cases</caption>" in html
    assert 'scope="col"' in html
    assert 'scope="row"' in html


def test_no_script_or_external_reference():
    html = render([make_record(name="a"), make_record(name="b")])
    assert "http" not in html
    assert "<script" not in html
    assert "src=" not in html


def test_escapes_provider_and_reasons():
    bad = make_record([case("I1.1", "fail", "x")], name=EVIL, version=EVIL)
    html = render([bad])
    assert "<script" not in html
    assert EVIL not in html
    assert "&lt;script&gt;" in html
    assert '"' not in html.split("<title>")[1].split("</title>")[0]


def test_reason_is_in_title_attribute_escaped():
    html = render([make_record([case("I1.1", "fail", "bad <b> status")])])
    assert 'title="bad &lt;b&gt; status"' in html


def test_two_providers_side_by_side():
    a = make_record([case("I1.1"), case("I2.1", "fail", "x")], name="alpha", version="1")
    b = make_record([case("I1.1", "skip", "no log")], name="beta", version="2")
    html = render([a, b])
    assert html.count('<th scope="col">alpha</th>') == 2
    assert html.count('<th scope="col">beta</th>') == 2
    match = re.search(r'<tr><th scope="row">I2.1</th>.*?</tr>', html)
    assert match
    row = match.group(0)
    assert ">fail<" in row
    assert ">-<" in row
    assert 'class="skip"' in html


def test_same_provider_twice_labelled_by_run_id():
    html = render([make_record(run_id="r1"), make_record(run_id="r2")])
    assert "fake (r1)" in html
    assert "fake (r2)" in html


def test_cases_sorted_naturally():
    cases = [case("I10.1"), case("I2.10"), case("I2.2"), case("A1.1")]
    html = render([make_record(cases)])
    order = re.findall(r'<th scope="row">([A-Z]\d+\.\d+)</th>', html)
    assert order == ["A1.1", "I2.2", "I2.10", "I10.1"]


def test_regression_marker_and_count():
    base = make_baseline(make_record([case("I1.1"), case("I1.2"), case("I1.3")]))
    now = make_record([case("I1.1", "fail", "x"), case("I1.2"), case("I9.9")])
    html = render([now], {"fake": base})
    assert html.count("REGRESSION") == 2  # I1.1 failed, I1.3 absent
    assert re.search(r"Regressions</th><td>2</td>", html)


def test_new_pass_has_no_marker_and_no_baseline_means_no_regression_row():
    base = make_baseline(make_record([case("I1.1")]))
    html = render([make_record([case("I1.1"), case("I2.1")])], {"fake": base})
    assert "REGRESSION" not in html
    plain = render([make_record()])
    assert "REGRESSION" not in plain
    assert "Regressions" not in plain


def test_baseline_of_other_provider_is_ignored():
    base = make_baseline(make_record([case("I1.1")], name="other"))
    html = render([make_record([case("I1.1", "fail", "x")])], {"other": base})
    assert "REGRESSION" not in html


def test_pass_rate_and_empty_run():
    html = render([make_record([case("I1.1"), case("I1.2"), case("I1.3", "fail", "x")])])
    assert "66.7%" in html
    assert "n/a" in render([make_record([])])


def test_deterministic():
    records = [make_record(name="a"), make_record(name="b", run_id="r2")]
    assert render(records) == render(records)
