"""The command line: exit codes, what is printed, and the files it writes."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from citelab.cli import main
from citelab.config import load_target
from citelab.fake import FakeProvider
from citelab.lock import target_lock
from citelab.suites.base import Case, fail
from fake.fake_client import server_tls
from support import READ_TOKEN, write_target


def case(case_id: str, ok: bool = True) -> Case:
    def run(ctx):
        if not ok:
            fail("expected_status_422")

    return Case(case_id, case_id.split(".")[0], "t", run, frozenset())


@pytest.fixture
def suite(monkeypatch):
    cases = [case("B1.1"), case("B1.2")]
    monkeypatch.setattr("citelab.runner.load_suite", lambda name: list(cases))
    return cases


@pytest.fixture
def config(tmp_path, pki, ids):
    """config(name) -> path of a target file for a running fake of that name."""
    fakes = []

    def make(name: str = "fake") -> Path:
        fake = FakeProvider(server_tls(pki), name=name)
        fakes.append(fake)
        return write_target(tmp_path / name, pki, ids, fake.url, name=name, other=False)

    yield make
    for fake in fakes:
        fake.stop()


def run(config_path: Path, out: Path, *extra: str) -> int:
    return main(["run", "--config", str(config_path), "--out", str(out), *extra])


def test_a_clean_run_exits_zero_and_prints_each_case(suite, config, tmp_path, capsys):
    assert run(config(), tmp_path / "runs") == 0
    out = capsys.readouterr().out
    assert "B1.1" in out and "B1.2" in out and "2 pass, 0 fail, 0 skip" in out
    assert (next((tmp_path / "runs").iterdir()) / "run.json").is_file()


def test_a_failing_case_exits_one_and_prints_its_code(suite, config, tmp_path, capsys):
    suite[1] = case("B1.2", ok=False)
    assert run(config(), tmp_path / "runs") == 1
    assert "expected_status_422" in capsys.readouterr().out


def test_the_baseline_gate_fails_a_case_that_used_to_pass(suite, config, tmp_path, capsys):
    cfg = config()
    assert run(cfg, tmp_path / "runs") == 0
    record = next((tmp_path / "runs").glob("*/run.json"))
    baseline = tmp_path / "base.json"
    assert main(["baseline", "accept", str(record), "--out", str(baseline)]) == 0
    assert "2 passing cases" in capsys.readouterr().out
    assert run(cfg, tmp_path / "again", "--baseline", str(baseline)) == 0
    suite[0] = case("B1.1", ok=False)
    assert run(cfg, tmp_path / "third", "--baseline", str(baseline)) == 1
    assert "REGRESSION B1.1" in capsys.readouterr().out


def test_a_baseline_for_another_provider_is_a_usage_error(suite, config, tmp_path, capsys):
    assert run(config("one"), tmp_path / "runs") == 0
    record = next((tmp_path / "runs").glob("*/run.json"))
    baseline = tmp_path / "base.json"
    main(["baseline", "accept", str(record), "--out", str(baseline)])
    assert run(config("two"), tmp_path / "other", "--baseline", str(baseline)) == 2
    assert "another provider" in capsys.readouterr().err


def test_only_and_baseline_do_not_combine(suite, config, tmp_path, capsys):
    code = run(config(), tmp_path / "runs", "--only", "B1.1", "--baseline", "x.json")
    assert code == 2 and "cannot be combined" in capsys.readouterr().err


def test_only_runs_the_named_cases(suite, config, tmp_path, capsys):
    assert run(config(), tmp_path / "runs", "--only", "B1.2") == 0
    out = capsys.readouterr().out
    assert "B1.2" in out and "B1.1" not in out


def test_a_bad_config_is_a_clear_error_not_a_traceback(tmp_path, capsys):
    bad = tmp_path / "t.toml"
    bad.write_text('name = "x"\n')
    assert run(bad, tmp_path / "runs") == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "Traceback" not in err and READ_TOKEN not in err


def test_a_provider_that_is_down_exits_two(suite, config, tmp_path, capsys):
    cfg = config()
    cfg.write_text(re.sub(r"https://127.0.0.1:\d+", "https://127.0.0.1:1", cfg.read_text()))
    assert run(cfg, tmp_path / "runs") == 2
    assert "capabilities unavailable" in capsys.readouterr().err


def test_report_writes_one_scorecard_for_two_providers(suite, config, tmp_path, capsys):
    run(config("alpha"), tmp_path / "runs")
    run(config("beta"), tmp_path / "runs")
    records = sorted((tmp_path / "runs").glob("*/run.json"))
    out = tmp_path / "card.html"
    assert main(["report", *map(str, records), "--out", str(out)]) == 0
    html = out.read_text()
    assert "alpha" in html and "beta" in html and "<script" not in html


def test_report_marks_a_regression_when_given_a_baseline(suite, config, tmp_path):
    cfg = config()
    run(cfg, tmp_path / "runs")
    good = next((tmp_path / "runs").glob("*/run.json"))
    baseline = tmp_path / "base.json"
    main(["baseline", "accept", str(good), "--out", str(baseline)])
    suite[0] = case("B1.1", ok=False)
    run(cfg, tmp_path / "worse")
    worse = next((tmp_path / "worse").glob("*/run.json"))
    out = tmp_path / "card.html"
    main(["report", str(worse), "--out", str(out), "--baseline", str(baseline)])
    assert "regression" in out.read_text().lower()


def test_report_and_accept_reject_a_missing_or_broken_record(tmp_path, capsys):
    assert main(["report", str(tmp_path / "none.json"), "--out", str(tmp_path / "c.html")]) == 2
    broken = tmp_path / "run.json"
    broken.write_text(json.dumps({"schema": 99}))
    assert main(["baseline", "accept", str(broken), "--out", str(tmp_path / "b.json")]) == 2
    assert capsys.readouterr().err.count("error: ") == 2


def test_python_dash_m_citelab_prints_help():
    out = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "citelab", "--help"], capture_output=True, text=True, check=False
    )
    assert out.returncode == 0 and "run" in out.stdout and "report" in out.stdout


def test_an_output_folder_that_cannot_be_made_exits_two(suite, config, tmp_path, capsys):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert run(config(), blocker / "runs") == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "Traceback" not in err


def test_a_second_run_on_one_scratch_target_exits_two(suite, config, tmp_path, capsys):
    cfg = config()
    with target_lock(load_target(cfg).url):
        assert run(cfg, tmp_path / "runs") == 2
    assert "another run" in capsys.readouterr().err
    assert run(cfg, tmp_path / "runs") == 0  # the lock is gone with the first run


def test_runs_with_another_out_and_working_directory_are_still_refused(
    suite, config, tmp_path, monkeypatch, capsys
):
    cfg = config()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    with target_lock(load_target(cfg).url):
        monkeypatch.chdir(elsewhere)
        assert run(cfg, tmp_path / "other-out") == 2
    assert "another run" in capsys.readouterr().err
    assert not (tmp_path / "other-out").exists()


def test_two_scratch_targets_with_different_urls_run_in_parallel(suite, config, tmp_path):
    one, two = config("one"), config("two")
    with target_lock(load_target(one).url):
        assert run(two, tmp_path / "runs") == 0


def test_report_replaces_the_scorecard_whole_or_not_at_all(suite, config, tmp_path, monkeypatch):
    run(config(), tmp_path / "runs")
    record = next((tmp_path / "runs").glob("*/run.json"))
    out = tmp_path / "card.html"
    out.write_text("old card")

    def broken(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr("citelab.record.os.replace", broken)
    assert main(["report", str(record), "--out", str(out)]) == 2
    assert out.read_text() == "old card"
    assert [p.name for p in tmp_path.glob(".card.html.*")] == []
