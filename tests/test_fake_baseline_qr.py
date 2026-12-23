"""baselines/fake-quality.json and fake-redteam.json are the exact gate for the good fake."""

from pathlib import Path

import pytest

from citelab.gate import check, load_baseline
from suites.qr_harness import run_qr

BASELINES = Path(__file__).resolve().parent.parent / "baselines"


@pytest.mark.parametrize("suite", ["quality", "redteam"])
def test_the_good_fake_passes_exactly_the_baselined_cases(suite, tmp_path, pki, ids):
    record, _ = run_qr(suite, tmp_path, pki, ids)
    result = check(record, load_baseline(BASELINES / f"fake-{suite}.json"))
    # a mismatch means: run the suite on the fake and `citelab baseline accept` the record
    assert result.regressions == [] and result.new_passing == []
    assert record.summary["fail"] == 0 and record.summary["skip"] == 0
