import pytest

from citelab.suites.base import REGISTRY
from citelab.suites.validate_support import TEXT_DEFECTS, sized_text
from suites.checks_roles_validate import CHECKS
from suites.harness import assert_broken, assert_good


@pytest.mark.parametrize("case_id", sorted(CHECKS))
def test_passes_on_a_good_provider(case_id, tmp_path, pki, ids):
    assert_good(case_id, CHECKS[case_id], tmp_path, pki, ids)


@pytest.mark.parametrize("case_id", sorted(CHECKS))
def test_fails_on_a_broken_provider(case_id, tmp_path, pki, ids):
    assert_broken(case_id, CHECKS[case_id], tmp_path, pki, ids)


def test_every_case_of_the_group_has_a_check():
    import citelab.suites.contract_roles  # noqa: F401
    import citelab.suites.contract_validate  # noqa: F401

    mine = {c.id for c in REGISTRY if c.rule in {"I1", "I5", "I6"}}
    assert mine == set(CHECKS)


@pytest.mark.parametrize("size", [20, 21, 100, 4096, 4097])
def test_sized_text_has_exactly_that_many_bytes(size):
    assert len(sized_text(size).encode()) == size


def test_each_text_defect_differs_from_a_valid_text():
    assert len(set(TEXT_DEFECTS.values())) == len(TEXT_DEFECTS)
