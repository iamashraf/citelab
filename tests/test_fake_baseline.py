"""baselines/fake.json is the exact gate for the good fake: a new or lost case shows here."""

from pathlib import Path

from citelab.config import load_target
from citelab.fake import FakeProvider
from citelab.gate import check, load_baseline
from citelab.runner import RunOptions, run_suite
from fake.fake_client import server_tls
from support import write_target

BASELINE = Path(__file__).resolve().parent.parent / "baselines" / "fake.json"


def test_the_good_fake_passes_exactly_the_baselined_cases(tmp_path, pki, ids):
    log = tmp_path / "p.log"
    log.touch()
    with FakeProvider(server_tls(pki), log_path=log) as fake:
        target = load_target(write_target(tmp_path / "t", pki, ids, fake.url, log=log))
        record, _ = run_suite(target, RunOptions(tmp_path / "runs"))
    result = check(record, load_baseline(BASELINE))
    # a mismatch means: run the suite on the fake and `citelab baseline accept` the record
    assert result.regressions == [] and result.new_passing == []
