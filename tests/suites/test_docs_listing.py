import pytest

from suites.checks_docs_listing import CHECKS
from suites.harness import assert_broken, assert_good


@pytest.mark.parametrize("case_id", sorted(CHECKS))
def test_passes_on_a_good_provider(case_id, tmp_path, pki, ids):
    assert_good(case_id, CHECKS[case_id], tmp_path, pki, ids)


@pytest.mark.parametrize("case_id", sorted(CHECKS))
def test_fails_on_a_broken_provider(case_id, tmp_path, pki, ids):
    assert_broken(case_id, CHECKS[case_id], tmp_path, pki, ids)
