"""Which cases each listing defect fails across the whole suites, and no others.

A defect may break more than the case that is meant to catch it, when one fault breaks the same
rule twice. EXPECTED is that set, per defect, and docs/coverage-v0.3.md explains each extra case.
"""

import pytest

from citelab.config import load_target
from citelab.fake import FakeProvider
from citelab.runner import RunOptions, run_suite
from fake.fake_client import server_tls
from support import write_target

# defect: (contract cases, contract-v0.4 cases) that fail
EXPECTED: dict[str, tuple[set[str], set[str]]] = {
    "updated_since_stamp_floored": ({"I8.7", "I8.7b"}, {"E-35"}),
    "updated_since_compare_floored": ({"I8.7", "I8.7b"}, {"E-35"}),
    "updated_at_backwards": ({"I8.7b"}, {"E-35"}),
    "updated_since_rounded_up": ({"I8.7", "I8.7b"}, {"E-35"}),
    "updated_since_floor_3s": ({"I8.7c"}, set()),
    "updated_since_floor_1500ms": ({"I8.7c"}, set()),
    "updated_since_ignored": ({"I8.4", "I8.7c"}, set()),
    "list_unstable": ({"I8.5", "I8.7b"}, set()),
    "list_unsorted": ({"I8.5"}, set()),
}


def failing(defect, suite, root, pki, ids, **config):
    root.mkdir(parents=True)
    log = root / "p.log"
    log.touch()
    with FakeProvider(server_tls(pki), defects=(defect,), log_path=log, **config) as fake:
        target = load_target(write_target(root / "t", pki, ids, fake.url, log=log))
        record, _ = run_suite(target, RunOptions(root / "runs", suite=suite))
    return {c.id for c in record.cases if c.outcome == "fail"}


@pytest.mark.parametrize("defect", EXPECTED)
def test_a_listing_defect_fails_exactly_its_expected_cases(defect, tmp_path, pki, ids):
    got = (
        failing(defect, "contract", tmp_path / "v03", pki, ids),
        failing(defect, "contract-v0.4", tmp_path / "v04", pki, ids, v04=True),
    )
    assert got == EXPECTED[defect]
