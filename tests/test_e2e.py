"""The whole contract suite through the CLI, over real mutual TLS, against the FakeProvider."""

import pytest

from citelab.cli import main
from citelab.fake import FakeProvider
from citelab.record import load_record
from citelab.suites.catalog import load_suite
from fake.fake_client import server_tls
from support import write_target


@pytest.fixture
def serve(tmp_path, pki, ids):
    """serve(**fake_kwargs, ingest=True) -> (config path, fake)."""
    started = []

    def start(ingest: bool = True, scratch: bool = True, **kw):
        log = tmp_path / "p.log"
        log.touch()
        fake = FakeProvider(server_tls(pki), log_path=log, **kw)
        started.append(fake)
        cfg = write_target(
            tmp_path / "t", pki, ids, fake.url, ingest=ingest, scratch=scratch, log=log
        )
        return cfg, fake

    yield start
    for fake in started:
        fake.stop()


def records(out):
    found = [load_record(p) for p in out.glob("*/run.json")]
    return sorted(found, key=lambda r: r.started)  # two runs can share the folder's second


def test_a_conformant_provider_passes_every_case_and_leaves_nothing(serve, tmp_path, capsys):
    cfg, fake = serve()
    assert main(["run", "--config", str(cfg), "--out", str(tmp_path / "runs")]) == 0
    (record,) = records(tmp_path / "runs")
    assert len(record.cases) == len(load_suite("contract"))
    assert record.summary["fail"] == 0 and record.scratch["leftovers"] == []
    skipped = {c.id: c.reason for c in record.cases if c.outcome == "skip"}
    assert set(skipped) <= {"S1.2", "S2.2", "I1.8"}, skipped  # optional features and no overload
    assert [d for d in fake.documents.values() if d.state != "withdrawn"] == []
    assert "0 fail" in capsys.readouterr().out


def test_two_runs_in_a_row_do_not_collide_on_ids_or_tombstones(serve, tmp_path):
    cfg, _ = serve()
    out = tmp_path / "runs"
    assert main(["run", "--config", str(cfg), "--out", str(out)]) == 0
    assert main(["run", "--config", str(cfg), "--out", str(out)]) == 0
    first, second = records(out)
    assert first.run_id != second.run_id and second.scratch["tombstones"] > 0


def test_a_broken_provider_exits_one_and_names_the_failed_rule(serve, tmp_path, capsys):
    cfg, _ = serve(defects=["no_token_ok"])
    assert main(["run", "--config", str(cfg), "--out", str(tmp_path / "runs")]) == 1
    (record,) = records(tmp_path / "runs")
    failed = {c.id for c in record.cases if c.outcome == "fail"}
    assert "I1.7" in failed and "no_token_ok" not in capsys.readouterr().out


def test_a_read_only_target_runs_only_what_it_can(serve, tmp_path):
    cfg, fake = serve(ingest=False, scratch=False)
    assert main(["run", "--config", str(cfg), "--out", str(tmp_path / "runs")]) == 0
    (record,) = records(tmp_path / "runs")
    by_id = {c.id: c for c in record.cases}
    assert by_id["B1.1"].outcome == "pass" and by_id["I2.1"].reason == "no ingest identity"
    assert fake.documents == {}


def test_a_target_not_marked_scratch_is_refused_and_untouched(serve, tmp_path, capsys):
    cfg, fake = serve(scratch=False)
    assert main(["run", "--config", str(cfg), "--out", str(tmp_path / "runs")]) == 2
    assert "not marked scratch" in capsys.readouterr().err and fake.documents == {}


def test_the_baseline_gate_and_scorecard_work_on_a_real_run(serve, tmp_path, capsys):
    cfg, _ = serve()
    out = tmp_path / "runs"
    main(["run", "--config", str(cfg), "--out", str(out)])
    record_path = next(out.glob("*/run.json"))
    baseline = tmp_path / "baseline.json"
    assert main(["baseline", "accept", str(record_path), "--out", str(baseline)]) == 0
    assert main(["run", "--config", str(cfg), "--out", str(out), "--baseline", str(baseline)]) == 0
    card = tmp_path / "card.html"
    assert main(["report", str(record_path), "--out", str(card)]) == 0
    assert "I2.4" in card.read_text() and "fake" in card.read_text()
    broken, _ = serve(defects=["stale_revision_accepted"])
    assert (
        main(["run", "--config", str(broken), "--out", str(out), "--baseline", str(baseline)]) == 1
    )
    assert "REGRESSION I2.2" in capsys.readouterr().out
