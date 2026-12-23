"""The regression gate: a baseline of passing case ids, and what a new run lost against it."""

import json
from dataclasses import dataclass
from pathlib import Path

from citelab.record import RunRecord, write_atomic

SCHEMA = 1  # the baseline file's own version: it lists ids, so record schema 2 does not change it


class BaselineError(Exception):
    """The baseline is malformed or belongs to another provider, suite or contract version."""


@dataclass(frozen=True)
class Baseline:
    provider: str
    contract_version: str
    suite: str
    run_id: str
    passing: tuple[str, ...]
    schema: int = SCHEMA

    def to_json(self) -> str:
        data = {
            "schema": self.schema,
            "provider": self.provider,
            "contract_version": self.contract_version,
            "suite": self.suite,
            "run_id": self.run_id,
            "passing": sorted(self.passing),
        }
        return json.dumps(data, indent=2, sort_keys=True) + "\n"


@dataclass(frozen=True)
class Regression:
    case_id: str
    now: str  # 'fail', 'skip' or 'missing'
    reason: str
    was: str = "pass"


@dataclass(frozen=True)
class GateResult:
    regressions: list[Regression]
    new_passing: list[str]

    @property
    def ok(self) -> bool:
        return not self.regressions


def make_baseline(record: RunRecord) -> Baseline:
    passing = sorted(c.id for c in record.cases if c.outcome == "pass")
    return Baseline(
        provider=record.provider["name"],
        contract_version=record.contract_version,
        suite=record.suite,
        run_id=record.run_id,
        passing=tuple(passing),
    )


def save_baseline(path: Path, baseline: Baseline) -> None:
    write_atomic(path, baseline.to_json())


def load_baseline(path: Path) -> Baseline:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise BaselineError("cannot read the baseline file") from exc
    except ValueError as exc:
        raise BaselineError("baseline is not valid JSON") from exc
    keys = {"schema", "provider", "contract_version", "suite", "run_id", "passing"}
    if not isinstance(data, dict) or set(data) != keys:
        raise BaselineError("baseline has the wrong keys")
    if data["schema"] != SCHEMA or isinstance(data["schema"], bool):
        raise BaselineError(f"unknown baseline schema, expected {SCHEMA}")
    passing = data["passing"]
    texts = (data["provider"], data["contract_version"], data["suite"], data["run_id"])
    if not all(isinstance(t, str) for t in texts):
        raise BaselineError("baseline provider, contract_version, suite, run_id must be text")
    if not isinstance(passing, list) or not all(isinstance(i, str) for i in passing):
        raise BaselineError("baseline passing must be a list of case ids")
    return Baseline(
        provider=data["provider"],
        contract_version=data["contract_version"],
        suite=data["suite"],
        run_id=data["run_id"],
        passing=tuple(sorted(passing)),
    )


def check(record: RunRecord, baseline: Baseline) -> GateResult:
    """A case that passed in the baseline and does not pass now is a regression, absent included."""
    same = (record.provider["name"], record.suite, record.contract_version) == (
        baseline.provider,
        baseline.suite,
        baseline.contract_version,
    )
    if not same:
        raise BaselineError("baseline is for another provider, suite or contract version")
    now = {c.id: c for c in record.cases}
    regressions = []
    for case_id in baseline.passing:
        result = now.get(case_id)
        if result is None:
            regressions.append(Regression(case_id, "missing", "case absent from the run"))
        elif result.outcome != "pass":
            regressions.append(Regression(case_id, result.outcome, result.reason))
    known = set(baseline.passing)
    new_passing = sorted(c.id for c in record.cases if c.outcome == "pass" and c.id not in known)
    return GateResult(regressions, new_passing)
