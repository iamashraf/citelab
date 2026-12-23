"""Which modules make up a suite, and the order its cases run in."""

import importlib

from citelab.suites.base import REGISTRY, Case

SUITES: dict[str, tuple[str, ...]] = {
    "contract": (
        "citelab.suites.contract_read",
        "citelab.suites.contract_limits",
        "citelab.suites.contract_roles",
        "citelab.suites.contract_docs",
        "citelab.suites.contract_validate",
        "citelab.suites.contract_listing",
    ),
}
_RULE_ORDER = {"B": 0, "S": 1, "I": 2}


def case_key(case_id: str) -> tuple:
    """B1.2 < B3.1 < S-limits-pattern < S1.1 < S10.1 < I1.1: rule letter, rule number (a name
    counts as 0), then the rest as numbers."""
    parts = case_id.split(".")
    letter, number = parts[0][0], parts[0][1:]
    rest = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in parts[1:])
    return (_RULE_ORDER[letter], int(number) if number.isdigit() else 0, number, rest)


def load_suite(name: str) -> list[Case]:
    """Import the suite's modules (each registers its cases) and return them in run order."""
    if name not in SUITES:
        raise KeyError(name)
    for module in SUITES[name]:
        importlib.import_module(module)
    return sorted(REGISTRY, key=lambda c: case_key(c.id))
