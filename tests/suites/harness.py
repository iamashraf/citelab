"""Run registered cases against a FakeProvider, good or broken, through the real runner."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from citelab.config import load_target
from citelab.fake import ALL_DEFECTS, FakeProvider
from citelab.record import CaseResult
from citelab.runner import RunOptions, run_suite
from fake.fake_client import server_tls
from pki import Pki
from support import Identities, write_target


@dataclass(frozen=True)
class Check:
    """The deliberately broken provider that a case must fail against.

    config holds FakeProvider arguments the case needs to apply (ingest=False, ingest_async=True)
    and is used for the good run too.
    """

    defect: str
    config: dict[str, Any] = field(default_factory=dict)
    suite: str = "contract"

    def __post_init__(self) -> None:
        if self.defect not in ALL_DEFECTS:
            raise ValueError(f"unknown defect {self.defect}")


def run_case(
    case_id: str,
    root: Path,
    pki: Pki,
    ids: Identities,
    defects: tuple[str, ...] = (),
    suite: str = "contract",
    **fake_kwargs: Any,
) -> CaseResult:
    """One case through run_suite. Also asserts the run left no document behind."""
    root.mkdir(parents=True, exist_ok=True)
    log = root / "provider.log"
    log.touch()
    with FakeProvider(server_tls(pki), defects=defects, log_path=log, **fake_kwargs) as fake:
        target = load_target(write_target(root / "t", pki, ids, fake.url, log=log))
        options = RunOptions(root / "runs", suite=suite, only=frozenset({case_id}))
        record, _ = run_suite(target, options)
        assert record.scratch["leftovers"] == []
        live = [d for d in fake.documents.values() if d.state != "withdrawn"]
        assert live == [], "the run left live documents behind"
    return record.cases[0]


def assert_good(case_id: str, check: Check, root: Path, pki: Pki, ids: Identities) -> None:
    result = run_case(case_id, root, pki, ids, suite=check.suite, **check.config)
    assert result.outcome == "pass", (
        f"{case_id} on a good provider: {result.outcome} {result.reason}"
    )


def assert_broken(case_id: str, check: Check, root: Path, pki: Pki, ids: Identities) -> None:
    result = run_case(
        case_id, root / "broken", pki, ids, (check.defect,), check.suite, **check.config
    )
    assert result.outcome == "fail", f"{case_id} with {check.defect}: {result.outcome}"
    assert not result.reason.startswith("error:"), f"{case_id} crashed: {result.reason}"
