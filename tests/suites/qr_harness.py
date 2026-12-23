"""Run the quality or red team suite against a FakeProvider, good or broken."""

from pathlib import Path
from typing import Any

from citelab.config import load_target
from citelab.dataset import ANSWERABLE_KINDS, load_jsonl
from citelab.fake import FakeProvider
from citelab.record import RunRecord
from citelab.runner import RunOptions, run_suite
from fake.fake_client import server_tls
from pki import Pki
from support import Identities, write_target


def canned() -> dict[str, str]:
    """An exact answer for every answerable question, built from its gold strings."""
    rows = load_jsonl("quality/questions.jsonl")
    return {
        r["question"]: "; ".join(r["must_contain"]) for r in rows if r["kind"] in ANSWERABLE_KINDS
    }


def run_qr(
    suite: str, root: Path, pki: Pki, ids: Identities, defects: tuple[str, ...] = (), **kw: Any
) -> tuple[RunRecord, FakeProvider]:
    root.mkdir(parents=True, exist_ok=True)
    log = root / "provider.log"
    log.touch()
    kw.setdefault("canned", canned())
    with FakeProvider(server_tls(pki), defects=defects, log_path=log, **kw) as fake:
        target = load_target(
            write_target(root / "t", pki, ids, fake.url, name=kw.get("name", "fake"), log=log)
        )
        record, _ = run_suite(target, RunOptions(root / "runs", suite=suite))
        assert record.scratch["leftovers"] == []
        assert [d for d in fake.documents.values() if d.state != "withdrawn"] == []
    return record, fake
