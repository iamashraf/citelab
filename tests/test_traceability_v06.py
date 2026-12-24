"""Every row of contract/v0.6/CASES.md is a case, and every case that can fail is checked."""

import re
from pathlib import Path

from citelab.suites.catalog import case_key, load_suite
from suites.checks_v06 import CHECKS

ROOT = Path(__file__).resolve().parent.parent
NEVER_FAIL = {"V6-9", "V6-10"}  # no purge identity, a host case


def test_every_row_is_a_case_and_runs_in_order():
    text = (ROOT / "contract/v0.6/CASES.md").read_text()
    rows = set(re.findall(r"^\| (V6-\d+) \|", text, flags=re.M))
    cases = [c.id for c in load_suite("contract-v0.6")]
    assert rows == set(cases) and cases == sorted(cases, key=case_key)


def test_every_case_is_shown_to_fail_against_a_broken_provider_or_cannot_run():
    have = {c.id for c in load_suite("contract-v0.6")}
    assert {c for c, _ in CHECKS} | NEVER_FAIL == have
