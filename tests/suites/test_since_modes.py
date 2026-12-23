"""E-35 and I8.7 hold on a provider with an exact filter and on one that floors it."""

import pytest

from suites.checks_docs_listing import CHECKS as LISTING
from suites.checks_v04 import CHECKS as V04
from suites.harness import Check, assert_broken, assert_good

MODES = [{}, {"updated_since_floor": True}]


def _with(check: Check, mode: dict) -> Check:
    return Check(check.defect, {**check.config, **mode}, check.suite)


@pytest.mark.parametrize("mode", MODES, ids=["exact", "floored"])
@pytest.mark.parametrize("case_id", ["I8.7", "E-35"])
def test_passes_in_both_modes(case_id, mode, tmp_path, pki, ids):
    check = _with(LISTING.get(case_id) or V04[case_id], mode)
    assert_good(case_id, check, tmp_path, pki, ids)


@pytest.mark.parametrize("mode", MODES, ids=["exact", "floored"])
def test_the_stamp_defect_fails_i8_7_in_both_modes(mode, tmp_path, pki, ids):
    assert_broken("I8.7", _with(LISTING["I8.7"], mode), tmp_path, pki, ids)
