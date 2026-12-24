"""baselines/fake-v06.json is the exact gate for the good v0.6 fake: a new or lost case shows."""

from pathlib import Path

import pytest

from citelab.config import load_target
from citelab.fake import FakeProvider
from citelab.gate import check, load_baseline
from citelab.runner import RunOptions, run_suite
from fake.fake_client import server_tls
from support import write_target

BASELINE = Path(__file__).resolve().parent.parent / "baselines" / "fake-v06.json"


def run(tmp_path, pki, ids, suite="contract-v0.6", **fake_kwargs):
    tmp_path.mkdir(exist_ok=True)
    log = tmp_path / "p.log"
    log.touch()
    with FakeProvider(server_tls(pki), log_path=log, **fake_kwargs) as fake:
        target = load_target(write_target(tmp_path / "t", pki, ids, fake.url, log=log))
        record, _ = run_suite(target, RunOptions(tmp_path / "runs", suite=suite))
        return record, fake


def test_the_good_v06_fake_passes_exactly_the_baselined_cases(tmp_path, pki, ids):
    record, fake = run(tmp_path, pki, ids, contract_v06=True)
    result = check(record, load_baseline(BASELINE))
    # a mismatch means: run the suite on the fake and `citelab baseline accept` the record
    assert result.regressions == [] and result.new_passing == []
    assert record.contract_version == "0.6" and record.summary["fail"] == 0
    assert record.scratch["leftovers"] == []
    assert [d for d in fake.documents.values() if d.state != "withdrawn"] == []


def test_the_cases_that_cannot_run_say_why(tmp_path, pki, ids):
    record, _ = run(tmp_path, pki, ids, contract_v06=True)
    reasons = {c.id: c.reason for c in record.cases if c.outcome == "skip"}
    assert reasons["V6-9"] == "no purge identity" and reasons["V6-10"] == "host case, not run"
    assert reasons["V6-2"] == "n/a: no model time to show"
    assert reasons["V6-8"] == "n/a: answered before the client closed" and len(record.cases) == 10
    assert record.summary["fail"] == 0


def test_a_v05_provider_skips_every_case(tmp_path, pki, ids):
    record, fake = run(tmp_path, pki, ids, evidence_budget=True)
    assert {c.reason for c in record.cases} == {"provider not v0.6"}
    assert fake.documents == {}


@pytest.mark.parametrize("suite", ["contract", "contract-v0.4", "contract-v0.5"])
def test_the_v06_fake_gives_the_same_outcomes_as_the_v05_fake(tmp_path, pki, ids, suite):
    base, _ = run(tmp_path / "a", pki, ids, suite, evidence_budget=True)
    record, _ = run(tmp_path / "b", pki, ids, suite, contract_v06=True)
    # a burst that happens to overload a fake skips or passes these: not a difference of the modes
    timing = {"S1.2", "S2.2", "E-47", "E-55"}
    outcomes = {c.id: c.outcome for c in record.cases if c.id not in timing}
    assert outcomes == {c.id: c.outcome for c in base.cases if c.id not in timing}
    assert record.summary["fail"] == 0 and record.scratch["leftovers"] == []
