"""baselines/fake-v04.json is the exact gate for the good v0.4 fake: a new or lost case shows."""

from pathlib import Path

from citelab.config import load_target
from citelab.fake import FakeProvider
from citelab.gate import check, load_baseline
from citelab.runner import RunOptions, run_suite
from fake.fake_client import server_tls
from support import write_target

BASELINE = Path(__file__).resolve().parent.parent / "baselines" / "fake-v04.json"


def run(tmp_path, pki, ids, **fake_kwargs):
    log = tmp_path / "p.log"
    log.touch()
    with FakeProvider(server_tls(pki), log_path=log, **fake_kwargs) as fake:
        target = load_target(write_target(tmp_path / "t", pki, ids, fake.url, log=log))
        record, _ = run_suite(target, RunOptions(tmp_path / "runs", suite="contract-v0.4"))
        return record, fake


def test_the_good_v04_fake_passes_exactly_the_baselined_cases(tmp_path, pki, ids):
    record, fake = run(tmp_path, pki, ids, v04=True)
    result = check(record, load_baseline(BASELINE))
    # a mismatch means: run the suite on the fake and `citelab baseline accept` the record
    assert result.regressions == [] and result.new_passing == []
    assert record.summary["fail"] == 0 and record.scratch["leftovers"] == []
    assert [d for d in fake.documents.values() if d.state != "withdrawn"] == []


def test_a_later_minor_runs_the_v04_suite_like_0_4(tmp_path, pki, ids):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    base, _ = run(tmp_path / "a", pki, ids, v04=True)
    record, fake = run(tmp_path / "b", pki, ids, v04=True, contract="0.5")
    assert record.contract_version == "0.5"
    outcomes = {c.id: c.outcome for c in record.cases}
    assert outcomes == {c.id: c.outcome for c in base.cases}
    assert record.summary["fail"] == 0 and record.scratch["leftovers"] == []


def test_a_v03_provider_skips_every_case_and_is_not_written_to(tmp_path, pki, ids):
    record, fake = run(tmp_path, pki, ids)
    assert {c.outcome for c in record.cases} == {"skip"}
    assert {c.reason for c in record.cases} == {"provider not v0.4"}
    assert fake.documents == {}
