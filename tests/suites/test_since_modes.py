"""E-35 and I8.7 to I8.7c hold on a provider with an exact filter and on one that floors it."""

import pytest

from suites.checks_docs_listing import CHECKS as LISTING
from suites.checks_v04 import CHECKS as V04
from suites.harness import Check, assert_broken, assert_good

MODES = [{}, {"updated_since_floor": True}]
MODE_IDS = ["exact", "floored"]
# a case and a defect that it fails against, besides the one in CHECKS
BROKEN = [
    ("I8.7", "updated_since_rounded_up"),
    ("I8.7b", "list_unstable"),
    ("I8.7c", "updated_since_floor_3s"),
]


def _with(check: Check, mode: dict, defect: str | None = None) -> Check:
    return Check(defect or check.defect, {**check.config, **mode}, check.suite)


@pytest.mark.parametrize("mode", MODES, ids=MODE_IDS)
@pytest.mark.parametrize("case_id", ["I8.7", "I8.7b", "I8.7c", "E-35"])
def test_passes_in_both_modes(case_id, mode, tmp_path, pki, ids):
    check = _with(LISTING.get(case_id) or V04[case_id], mode)
    assert_good(case_id, check, tmp_path, pki, ids)


@pytest.mark.parametrize("mode", MODES, ids=MODE_IDS)
def test_the_stamp_defect_fails_i8_7_in_both_modes(mode, tmp_path, pki, ids):
    assert_broken("I8.7", _with(LISTING["I8.7"], mode), tmp_path, pki, ids)


@pytest.mark.parametrize("mode", MODES, ids=MODE_IDS)
@pytest.mark.parametrize(("case_id", "defect"), BROKEN)
def test_each_filter_defect_fails_its_case_in_both_modes(case_id, defect, mode, tmp_path, pki, ids):
    assert_broken(case_id, _with(LISTING[case_id], mode, defect), tmp_path, pki, ids)
