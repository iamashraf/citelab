"""Build run records for the record, gate and scorecard tests."""

from citelab.record import CaseResult, RunRecord


def case(case_id: str, outcome: str = "pass", reason: str = "", ms: int = 5) -> CaseResult:
    return CaseResult(case_id, case_id.split(".")[0], outcome, reason, ms)


def make_record(
    cases: list[CaseResult] | None = None,
    *,
    name: str = "fake",
    version: str = "1.0",
    run_id: str = "r1",
    suite: str = "context",
    contract: str = "1",
) -> RunRecord:
    return RunRecord(
        run_id=run_id,
        started="2026-01-01T10:00:00+00:00",
        finished="2026-01-01T10:01:00+00:00",
        provider={"name": name, "version": version, "index_version": "i1"},
        contract_version=contract,
        suite=suite,
        citelab_version="0.1.0",
        scratch={"swept": 0, "tombstones": 1, "leftovers": []},
        cases=cases if cases is not None else [case("I1.1"), case("I2.1", "fail", "bad status")],
    )
