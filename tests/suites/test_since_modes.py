"""E-35 and I8.7 to I8.7c hold on a provider with an exact filter, one that floors it, a skewed
provider clock and a scratch provider that has a second writer."""

import pytest

from suites.checks_docs_listing import CHECKS as LISTING
from suites.checks_v04 import CHECKS as V04
from suites.harness import Check, assert_broken, assert_good

MODES = [{}, {"updated_since_floor": True}]
MODE_IDS = ["exact", "floored"]
CASES = ["I8.7", "I8.7b", "I8.7c", "E-35"]
# a case and a defect that it fails against, besides the one in CHECKS
BROKEN = [
    ("I8.7b", "list_unstable"),
    ("I8.7c", "updated_since_floor_3s"),
    ("I8.7c", "updated_since_floor_1500ms"),
]


def _with(check: Check, mode: dict, defect: str | None = None) -> Check:
    return Check(defect or check.defect, {**check.config, **mode}, check.suite)


def _check(case_id: str) -> Check:
    return LISTING.get(case_id) or V04[case_id]


@pytest.mark.parametrize("mode", MODES, ids=MODE_IDS)
@pytest.mark.parametrize("case_id", CASES)
def test_passes_in_both_modes(case_id, mode, tmp_path, pki, ids):
    assert_good(case_id, _with(_check(case_id), mode), tmp_path, pki, ids)


@pytest.mark.parametrize("offset", [-30.0, 30.0], ids=["behind", "ahead"])
@pytest.mark.parametrize("case_id", CASES)
def test_a_provider_clock_that_differs_from_ours_changes_nothing(
    case_id, offset, tmp_path, pki, ids
):
    assert_good(case_id, _with(_check(case_id), {"clock_offset_s": offset}), tmp_path, pki, ids)


@pytest.mark.parametrize("case_id", CASES)
@pytest.mark.parametrize("run", [1, 2, 3])
def test_a_provider_with_a_100_ms_tick_and_an_exact_filter_passes(case_id, run, tmp_path, pki, ids):
    # conformant: the stamps have a fraction, so no half second rule applies to them
    assert_good(case_id, _with(_check(case_id), {"clock_tick_s": 0.1}), tmp_path, pki, ids)


def test_a_second_writer_between_two_lists_does_not_fail_i8_7b(tmp_path, pki, ids):
    assert_good("I8.7b", _with(LISTING["I8.7b"], {"shared_writer": True}), tmp_path, pki, ids)


@pytest.mark.parametrize("case_id", ["I8.7", "I8.7b", "E-35"])
def test_whole_second_stamps_with_an_exact_filter_fail(case_id, tmp_path, pki, ids):
    # the citetrail bug: updated_at reported and stored to the second, the filter compared exactly
    check = _check(case_id)
    assert_broken(case_id, _with(check, {}, "updated_since_stamp_floored"), tmp_path, pki, ids)


@pytest.mark.parametrize("case_id", ["I8.7", "I8.7b", "E-35"])
def test_the_artificial_compare_floored_defect_fails_too(case_id, tmp_path, pki, ids):
    # reports a stamp with milliseconds and compares it floored, which no real provider does
    check = _check(case_id)
    assert_broken(case_id, _with(check, {}, "updated_since_compare_floored"), tmp_path, pki, ids)


def test_a_second_write_stamped_before_the_first_fails_i8_7b(tmp_path, pki, ids):
    assert_broken("I8.7b", _with(LISTING["I8.7b"], {}, "updated_at_backwards"), tmp_path, pki, ids)


def test_a_rounded_up_filter_fails_i8_7(tmp_path, pki, ids):
    # exact mode; in floored mode it fails as well, by the filter half a second after the stamp
    assert_broken(
        "I8.7", _with(LISTING["I8.7"], {}, "updated_since_rounded_up"), tmp_path, pki, ids
    )


@pytest.mark.parametrize("mode", MODES, ids=MODE_IDS)
@pytest.mark.parametrize(("case_id", "defect"), BROKEN)
def test_each_filter_defect_fails_its_case_in_both_modes(case_id, defect, mode, tmp_path, pki, ids):
    assert_broken(case_id, _with(LISTING[case_id], mode, defect), tmp_path, pki, ids)
