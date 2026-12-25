"""Every row of contract/v0.4/CASES.md is a case or a host case, and every case is checked."""

import re
from pathlib import Path

from citelab.fake.defects_v04 import V04_DEFECTS
from citelab.suites.catalog import case_key, load_suite
from suites.checks_v04 import CHECKS, MORE, UNREACHABLE

ROOT = Path(__file__).resolve().parent.parent
CASE_ID = re.compile(r"E-\d\d[a-d]?")
HOST = {"E-32", "E-33", "E-42", "E-43", "E-44", "E-56", "E-57", "E-58", "E-59", "E-60"}
HOST |= {"E-61", "E-70"}
EM_DASH = chr(0x2014)


def rows_in_cases_md() -> set[str]:
    text = (ROOT / "contract/v0.4/CASES.md").read_text()
    return set(re.findall(r"^\| (E-\d\d[a-d]?)(?: \([^)]*\))? \|", text, flags=re.M))


def test_every_row_is_a_case_or_a_host_case():
    have = {c.id for c in load_suite("contract-v0.4")}
    assert rows_in_cases_md() == have | HOST
    assert have.isdisjoint(HOST)


def test_case_ids_are_well_formed_unique_and_sorted_for_running():
    cases = load_suite("contract-v0.4")
    ids = [c.id for c in cases]
    assert len(ids) == len(set(ids)) and all(CASE_ID.fullmatch(i) for i in ids)
    assert ids == sorted(ids, key=case_key)
    assert all(c.title and EM_DASH not in c.title for c in cases)


def test_the_v03_suite_does_not_hold_v04_cases_and_the_reverse():
    assert not {c.id for c in load_suite("contract")} & {c.id for c in load_suite("contract-v0.4")}


def test_every_case_is_shown_to_fail_against_a_broken_provider_or_cannot_run():
    have = {c.id for c in load_suite("contract-v0.4")}
    assert set(CHECKS) | UNREACHABLE == have
    assert set(CHECKS).isdisjoint(UNREACHABLE)


def test_every_v04_defect_is_used_by_a_case():
    used = {c.defect for c in CHECKS.values()} | {d for ds in MORE.values() for d in ds}
    assert used >= set(V04_DEFECTS)


def test_the_host_cases_are_listed_in_the_coverage_doc():
    text = (ROOT / "docs/coverage-v0.4.md").read_text()
    assert all(case_id in text for case_id in HOST)
    assert "host case, not run" in text
