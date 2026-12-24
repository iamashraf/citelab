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
    "quality": ("citelab.suites.quality",),
    "redteam": ("citelab.suites.redteam",),
    "live-regressions": ("citelab.suites.live_regressions",),
    "contract-v0.4": (
        "citelab.suites.v04_retain",
        "citelab.suites.v04_links",
        "citelab.suites.v04_views",
        "citelab.suites.v04_restore",
        "citelab.suites.v04_misc",
    ),
    "contract-v0.5": ("citelab.suites.v05_budget",),
    "contract-v0.6": ("citelab.suites.v06_latency",),
}
REQUIRES = {
    "contract-v0.4": "0.4",
    "contract-v0.5": "0.5",
    "contract-v0.6": "0.6",
}  # a suite that runs from this minor on (a later minor adds, never removes)
READ_ONLY = frozenset({"quality", "live-regressions"})  # never writes, even with an ingest identity
_RULE_ORDER = {"B": 0, "S": 1, "I": 2, "E": 3, "Q": 4, "R": 5, "L": 6, "V": 7}


def case_key(case_id: str) -> tuple:
    """B1.2 < B3.1 < S-limits-pattern < S1.1 < S10.1 < I1.1: rule letter, rule number (a name
    counts as 0), then the rest as numbers."""
    if case_id[:2] in ("Q-", "R-", "L-"):  # Q-a006, R-I01, L-l001: by name
        return (_RULE_ORDER[case_id[0]], 0, case_id[2:], ())
    if case_id[:3] in ("V5-", "V6-"):  # V5-12 after V5-2
        return (_RULE_ORDER["V"], int(case_id[3:]), "", ())
    if case_id.startswith("E-"):  # E-25a: the number, then the letter
        digits = case_id[2:].rstrip("abcd")
        return (_RULE_ORDER["E"], int(digits), case_id[2 + len(digits) :], ())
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
    mine = [c for c in REGISTRY if c.run.__module__ in SUITES[name]]
    return sorted(mine, key=lambda c: case_key(c.id))
