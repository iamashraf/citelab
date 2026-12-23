"""Every rule of CASES.md has a case, every case has a broken provider it fails against."""

import re
from pathlib import Path

from citelab.suites.catalog import case_key, load_suite
from suites.checks_docs_listing import CHECKS as DOCS
from suites.checks_read import CHECKS as READ
from suites.checks_roles_validate import CHECKS as ROLES

ROOT = Path(__file__).resolve().parent.parent
NO_PROVIDER_CHECK = {"B2"}  # CASES.md: provider-side check is "n/a" (host behaviour only)
CASE_ID = re.compile(r"[BSI]\d+\.\d+[a-z]?(\.[a-z_]+)?|S-limits-pattern")
EM_DASH = chr(0x2014)


def rules_in_cases_md() -> set[str]:
    text = (ROOT / "contract/v0.3/CASES.md").read_text()
    table = text.split("## Not covered")[0]
    return set(re.findall(r"^\| ([BSI]\d+) \|", table, flags=re.M))


def test_cases_md_lists_the_expected_rules():
    assert {"B1", "B5", "S1", "S10", "I1", "I8"} <= rules_in_cases_md()


def test_every_provider_side_rule_has_a_case_and_no_case_names_an_unknown_rule():
    have = {c.rule for c in load_suite("contract")}
    rules = rules_in_cases_md()
    assert rules - NO_PROVIDER_CHECK - have == set(), "rules without a case"
    assert have - rules == set(), "cases for rules that CASES.md does not have"


def test_case_ids_are_unique_well_formed_and_sorted_for_running():
    cases = load_suite("contract")
    ids = [c.id for c in cases]
    assert len(ids) == len(set(ids)) and all(CASE_ID.fullmatch(i) for i in ids)
    assert ids == sorted(ids, key=case_key)
    assert all(c.title and EM_DASH not in c.title for c in cases)


def test_every_case_is_shown_to_fail_against_a_broken_provider():
    checked = {**READ, **ROLES, **DOCS}
    assert len(checked) == len(READ) + len(ROLES) + len(DOCS), "a case is checked twice"
    assert {c.id for c in load_suite("contract")} == set(checked)


def test_the_contract_files_are_the_copies_of_record():
    assert (ROOT / "contract/v0.3/openapi.yaml").is_file()
    assert "0.3-draft" in (ROOT / "contract/v0.3/openapi.yaml").read_text()
