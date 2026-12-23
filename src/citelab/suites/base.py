"""A case: one check, keyed by a rule id of CASES.md, with a pass, fail or skip outcome."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, NoReturn

if TYPE_CHECKING:
    from citelab.suites.context import Ctx


class Outcome(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    SKIP = "skip"


class Need(StrEnum):
    """What a case needs from the target. A missing need is a skip with a stated reason."""

    INGEST = "ingest"  # an ingest identity is configured
    OTHER = "other"  # a third valid certificate is configured
    LOG = "log"  # a provider log file is configured
    SEED = "seed"  # the seed document was written and indexed


NEED_REASON = {
    Need.INGEST: "no ingest identity",
    Need.OTHER: "no other identity",
    Need.LOG: "no log",
    Need.SEED: "no seed (no ingest identity)",
}


class CaseFailed(Exception):
    """The provider broke a rule. The reason holds codes and ids, never document or query text."""


class CaseSkipped(Exception):
    pass


def fail(reason: str) -> NoReturn:
    raise CaseFailed(reason)


def skip(reason: str) -> NoReturn:
    raise CaseSkipped(reason)


STATUSES = ("found", "none")


def known(value: object, allowed: tuple[str, ...]) -> str:
    """A provider value for a failure reason. Only a fixed word is echoed, anything else is 'other',
    so provider text never reaches a record."""
    return value if isinstance(value, str) and value in allowed else "other"


def expect(condition: object, reason: str) -> None:
    if not condition:
        fail(reason)


def expect_status(reply: object, status: int, what: str) -> None:
    """Fail unless the reply has this status. Names the transport failure when there is none."""
    got = getattr(reply, "failure", None) or getattr(reply, "status", None)
    expect(got == status, f"{what}: expected {status}, got {got}")


@dataclass(frozen=True)
class Case:
    id: str  # "I2.3": the CASES.md rule, a dot, a number
    rule: str
    title: str
    run: Callable[[Ctx], str | None]  # a pass may return a fixed reason word
    needs: frozenset[Need]


REGISTRY: list[Case] = []


def case(
    case_id: str, title: str, needs: tuple[Need, ...] = (), rule: str | None = None
) -> Callable:
    """Register a function as a case. The id's rule is the part before the first dot, unless a
    case id that is no CASES.md rule (S-limits-pattern) names its rule."""

    def register(run: Callable[[Ctx], str | None]) -> Callable[[Ctx], str | None]:
        if any(c.id == case_id for c in REGISTRY):
            raise ValueError(f"duplicate case id {case_id}")
        REGISTRY.append(Case(case_id, rule or case_id.split(".")[0], title, run, frozenset(needs)))
        return run

    return register
