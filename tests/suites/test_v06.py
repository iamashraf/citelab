import pytest

from suites.checks_v06 import CHECKS
from suites.harness import assert_broken, assert_good


@pytest.mark.parametrize("case_id", sorted({c for c, _ in CHECKS}))
def test_passes_on_a_good_provider(case_id, tmp_path, pki, ids):
    check = next(k for c, k in CHECKS if c == case_id)
    assert_good(case_id, check, tmp_path, pki, ids)


@pytest.mark.parametrize("case_id, check", CHECKS, ids=[f"{c}-{k.defect}" for c, k in CHECKS])
def test_fails_on_a_broken_provider(case_id, check, tmp_path, pki, ids):
    assert_broken(case_id, check, tmp_path, pki, ids)
