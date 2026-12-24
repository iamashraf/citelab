"""baselines/fake-v05.json is the exact gate for the good v0.5 fake: a new or lost case shows."""

from pathlib import Path

from citelab.config import load_target
from citelab.fake import FakeProvider
from citelab.gate import check, load_baseline
from citelab.runner import RunOptions, run_suite
from fake.fake_client import server_tls
from support import write_target

BASELINE = Path(__file__).resolve().parent.parent / "baselines" / "fake-v05.json"


def run(tmp_path, pki, ids, **fake_kwargs):
    log = tmp_path / "p.log"
    log.touch()
    with FakeProvider(server_tls(pki), log_path=log, **fake_kwargs) as fake:
        target = load_target(write_target(tmp_path / "t", pki, ids, fake.url, log=log))
        record, _ = run_suite(target, RunOptions(tmp_path / "runs", suite="contract-v0.5"))
        return record, fake


def test_the_good_v05_fake_passes_exactly_the_baselined_cases(tmp_path, pki, ids):
    record, fake = run(tmp_path, pki, ids, evidence_budget=True)
    result = check(record, load_baseline(BASELINE))
    # a mismatch means: run the suite on the fake and `citelab baseline accept` the record
    assert result.regressions == [] and result.new_passing == []
    assert record.contract_version == "0.5" and record.summary["fail"] == 0
    assert record.scratch["leftovers"] == []
    assert [d for d in fake.documents.values() if d.state != "withdrawn"] == []


def test_a_fake_without_the_mode_skips_V5_1_to_12_and_passes_V5_13(tmp_path, pki, ids):
    record, _ = run(tmp_path, pki, ids, v04=True, contract="0.5")
    outcomes = {c.id: (c.outcome, c.reason) for c in record.cases}
    assert outcomes.pop("V5-13") == ("pass", "")
    assert set(outcomes.values()) == {("skip", "n/a: no evidence_budget")}
    assert len(outcomes) == 12 and record.summary["fail"] == 0


def test_a_v04_provider_skips_every_case(tmp_path, pki, ids):
    record, fake = run(tmp_path, pki, ids, v04=True)
    assert {c.reason for c in record.cases} == {"provider not v0.5"}
    assert fake.documents == {}
