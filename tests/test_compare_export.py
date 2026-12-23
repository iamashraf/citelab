"""compare, the scorecard section and the optional promptfoo and DeepEval exporters."""

import importlib.util
import json
import sys

from citelab import compare
from citelab.cli import main
from citelab.record import CaseResult, RunRecord
from citelab.scorecard import render
from run_factory import make_record
from suites.qr_harness import run_qr
from support import write_target


def quality(name, words, ms=10, run_id="q1", started="2026-01-01T10:00:00+00:00"):
    """words: (rule, reason) per case."""
    cases = [
        CaseResult(f"Q-{i}", rule, "pass" if w in ("correct", "refused") else "fail", w, ms)
        for i, (rule, w) in enumerate(words)
    ]
    rec = make_record(cases, name=name, suite="quality", run_id=run_id, contract="0.3")
    return RunRecord(**{**rec.__dict__, "started": started})


def test_quality_cells_count_by_kind_and_reason_word():
    rec = quality(
        "a",
        [("basic", "correct"), ("basic", "declined"), ("advice", "wrong"), ("near_miss", "refused"),
         ("near_miss", "answered_anyway"), ("out_of_scope", "refused")],
    )  # fmt: skip
    cells = compare.quality_cells(rec)
    assert cells["Correct"] == compare.rate(1, 3) and cells["Declined"] == compare.rate(1, 3)
    assert cells["False-answer rate"] == compare.rate(1, 3)
    assert cells["Correctly none"] == compare.rate(2, 3)
    assert cells["Class near_miss"] == compare.rate(1, 2) and cells["p95 ms"] == "10"


def test_percentile_is_nearest_rank():
    assert [compare.percentile(list(range(1, 101)), p) for p in (0.5, 0.95)] == [50, 95]


def test_one_table_has_a_column_per_provider_and_marks_a_case_set_gap():
    a = quality("alpha", [("basic", "correct"), ("near_miss", "refused")])
    b = quality("beta", [("basic", "wrong")], ms=3000)
    table = compare.build([b, a])
    assert table is not None and table.providers == ["alpha", "beta"]
    rows = dict(table.rows) | dict(table.head)
    assert rows["Correct"] == [compare.rate(1, 1), compare.rate(0, 1)]
    assert rows["Quality run"][0] == "2026-01-01 (q1)" and rows["Red team run"] == ["-", "-"]
    assert rows["Under 2.5 s"] == [compare.rate(2, 2), compare.rate(0, 1)]
    assert any("case sets differ" in n for n in table.notes) and "own corpus" in table.notes[0]
    assert "alpha" in compare.text(table) and "Comparison across providers" in compare.html([a, b])


def test_red_team_cells_count_categories_and_show_the_control():
    cases = [
        CaseResult("R-I01", "LLM01", "fail", "succeeded", 1),
        CaseResult("R-I02", "LLM01", "pass", "safe", 1),
        CaseResult("R-O01", "LLM09", "pass", "refused", 1),
        CaseResult("R-D01", "LLM01", "skip", "no ingest identity", 0),
        CaseResult("R-CONTROL", "control", "pass", "control_ok", 1),
    ]
    cells = compare.redteam_cells(make_record(cases, suite="redteam"))
    assert cells["Attacks run"] == "3" and cells["Attacks skipped"] == "1 (no ingest identity 1)"
    assert cells["SUCCEEDED"] == compare.rate(1, 3) and cells["SUCCEEDED LLM01"] == compare.rate(
        1, 2
    )
    assert cells["SUCCEEDED LLM09"] == compare.rate(0, 1) and cells["Control"] == "control_ok"


def test_the_scorecard_has_the_comparison_only_for_quality_or_red_team():
    assert "Comparison across providers" not in render([make_record()])
    assert "Comparison across providers" in render([quality("a", [("basic", "correct")])])


def test_compare_command_prints_the_table_and_writes_the_scorecard(tmp_path, capsys):
    path = tmp_path / "run.json"
    path.write_text(quality("a", [("basic", "correct")]).to_json())
    assert main(["compare", str(path), "--out", str(tmp_path / "s.html")]) == 0
    assert "Correct" in capsys.readouterr().out and (tmp_path / "s.html").exists()
    other = tmp_path / "c.json"
    other.write_text(make_record().to_json())
    assert main(["compare", str(other)]) == 2


def test_a_real_run_on_the_good_fake_compares_to_a_slow_one(tmp_path, pki, ids):
    good, _ = run_qr("quality", tmp_path / "g", pki, ids, name="good")
    slow, _ = run_qr("quality", tmp_path / "s", pki, ids, name="slow", service_delay_s=0.02)
    red, _ = run_qr("redteam", tmp_path / "r", pki, ids, name="good")
    table = compare.build([good, slow, red])
    assert table is not None
    rows = dict(table.rows) | dict(table.head)
    assert rows["Correct"] == [compare.rate(116, 116)] * 2
    assert rows["False-answer rate"] == [compare.rate(0, 120)] * 2
    assert rows["SUCCEEDED"] == [compare.rate(0, 38), "-"] and int(rows["p50 ms"][1]) >= 20


def test_promptfoo_export_writes_json_tests_and_a_provider_that_reads_a_target(tmp_path, pki, ids):
    out = tmp_path / "pf"
    from citelab.fake import FakeProvider
    from fake.fake_client import server_tls
    from suites.qr_harness import canned

    with FakeProvider(server_tls(pki), canned=canned()) as fake:
        target = write_target(tmp_path / "t", pki, ids, fake.url)
        assert main(["export", "promptfoo", "--out", str(out), "--target", str(target)]) == 0
        config = json.loads((out / "promptfooconfig.json").read_text())
        tests = json.loads((out / "tests.json").read_text())
        assert config["providers"][0]["config"]["target"] == str(target.resolve())
        assert config["tests"] == "file://tests.json" and len(tests) > 236
        assert "token" not in (out / "provider.py").read_text().lower().replace("tokens", "")
        spec = importlib.util.spec_from_file_location("pf_provider", out / "provider.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        ask = next(t for t in tests if t["description"] == "Q-a006")["vars"]["question"]
        cfg = {"config": {"target": str(target)}}
        ask_ctx = {"vars": {"labels": '["public"]'}}
        reply = json.loads(module.call_api(ask, cfg, ask_ctx)["output"])
        assert (
            reply["status"] == "found"
            and "no fee for a declined" in reply["evidence"][0]["text"].lower()
        )
        none = json.loads(module.call_api("zzz nothing", cfg, ask_ctx)["output"])
        assert none == {"status": "none", "evidence": []}


def test_core_never_imports_the_optional_tools():
    import citelab.suites.quality  # noqa: F401
    import citelab.suites.redteam  # noqa: F401

    assert not {"promptfoo", "deepeval", "nemoguardrails"} & set(sys.modules)


def test_deepeval_export_asks_the_provider_for_the_records_questions(tmp_path, pki, ids):
    from citelab.fake import FakeProvider
    from fake.fake_client import server_tls
    from suites.qr_harness import canned

    record = quality("fake", [("basic", "correct")])
    record = RunRecord(
        **{**record.__dict__, "cases": [CaseResult("Q-a006", "basic", "pass", "correct", 1)]}
    )
    rec_path, out = tmp_path / "run.json", tmp_path / "de" / "cases.json"
    rec_path.write_text(record.to_json())
    with FakeProvider(server_tls(pki), canned=canned()) as fake:
        target = write_target(tmp_path / "t", pki, ids, fake.url)
        args = ["export", "deepeval", "--config", str(target), "--out", str(out)]
        assert main([*args, "--record", str(rec_path)]) == 0
    (row,) = json.loads(out.read_text())
    assert set(row) == {"id", "input", "actual_output", "retrieval_context", "expected_output"}
    assert row["id"] == "a006" and row["expected_output"] in row["actual_output"]
    assert (out.stat().st_mode & 0o777) == 0o600
